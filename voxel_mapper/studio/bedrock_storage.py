"""Small typed C ABI adapter to our optional BSD LevelDB/zlib storage wheel.

No system LevelDB fallback: vanilla LevelDB cannot read Minecraft's compression.
The optional package pins and ships the correct native library beside its licences.
"""
import ctypes as C
import os
from functools import lru_cache
from pathlib import Path

class StorageError(ValueError):
    pass

@lru_cache(maxsize=1)
def _library():
    try:
        from voxel_mapper_bedrock_storage import library_path
        lib=C.CDLL(str(library_path()))
    except (ImportError,OSError) as exc:
        raise StorageError('Bedrock storage is unavailable. Install the optional native/bedrock_storage package for this platform.') from exc
    pointer=C.c_void_p;size=C.c_size_t;error=C.POINTER(pointer)
    def bind(name,result,*args):
        function=getattr(lib,'leveldb_'+name);function.restype=result;function.argtypes=list(args)
    bind('options_create',pointer)
    bind('options_destroy',None,pointer)
    for option in ('create_if_missing','error_if_exists','paranoid_checks'):
        bind('options_set_'+option,None,pointer,C.c_ubyte)
    bind('options_set_compression',None,pointer,C.c_int)
    bind('options_set_write_buffer_size',None,pointer,size)
    bind('open',pointer,pointer,C.c_char_p,error)
    bind('close',None,pointer)
    bind('free',None,pointer)
    bind('readoptions_create',pointer)
    bind('readoptions_destroy',None,pointer)
    bind('readoptions_set_verify_checksums',None,pointer,C.c_ubyte)
    bind('readoptions_set_fill_cache',None,pointer,C.c_ubyte)
    bind('writeoptions_create',pointer)
    bind('writeoptions_destroy',None,pointer)
    bind('writeoptions_set_sync',None,pointer,C.c_ubyte)
    bind('get',pointer,pointer,pointer,C.c_char_p,size,C.POINTER(size),error)
    bind('writebatch_create',pointer)
    bind('writebatch_destroy',None,pointer)
    bind('writebatch_put',None,pointer,C.c_char_p,size,C.c_char_p,size)
    bind('writebatch_delete',None,pointer,C.c_char_p,size)
    bind('write',None,pointer,pointer,pointer,error)
    bind('create_iterator',pointer,pointer,pointer)
    bind('iter_destroy',None,pointer)
    bind('iter_seek_to_first',None,pointer)
    bind('iter_valid',C.c_ubyte,pointer)
    bind('iter_next',None,pointer)
    bind('iter_key',pointer,pointer,C.POINTER(size))
    bind('iter_value',pointer,pointer,C.POINTER(size))
    bind('iter_get_error',None,pointer,error)
    bind('compact_range',None,pointer,C.c_char_p,size,C.c_char_p,size)
    return lib


def available():
    try:_library();return True
    except (StorageError,AttributeError):return False


def require_storage():
    _library()


class Database:
    def __init__(self,path,create=False):
        self.lib=_library();self.handle=None;self.read=None;self.write=None
        options=self.lib.leveldb_options_create()
        try:
            self.lib.leveldb_options_set_create_if_missing(options,int(create))
            self.lib.leveldb_options_set_error_if_exists(options,int(create))
            self.lib.leveldb_options_set_paranoid_checks(options,1)
            self.lib.leveldb_options_set_compression(options,4) # Bedrock raw DEFLATE.
            self.lib.leveldb_options_set_write_buffer_size(options,4*1024*1024)
            error=C.c_void_p()
            self.handle=self.lib.leveldb_open(options,str(Path(path).resolve()).encode('utf-8'),C.byref(error))
            self._error(error)
            if not self.handle:raise StorageError('LevelDB did not open the world database')
            self.read=self.lib.leveldb_readoptions_create()
            self.lib.leveldb_readoptions_set_verify_checksums(self.read,1)
            self.lib.leveldb_readoptions_set_fill_cache(self.read,0)
            self.write=self.lib.leveldb_writeoptions_create()
            self.lib.leveldb_writeoptions_set_sync(self.write,1)
        except BaseException:
            self.close();raise
        finally:self.lib.leveldb_options_destroy(options)

    def _error(self,error):
        if error.value:
            try:message=C.string_at(error).decode('utf-8','replace')[:400]
            finally:self.lib.leveldb_free(error)
            raise StorageError('Bedrock LevelDB error: '+message)

    def _open(self):
        if not self.handle:raise StorageError('World database is closed')

    def get(self,key):
        self._open();size=C.c_size_t();error=C.c_void_p()
        data=self.lib.leveldb_get(self.handle,self.read,key,len(key),C.byref(size),C.byref(error))
        self._error(error)
        if not data:raise KeyError(key)
        try:return C.string_at(data,size.value)
        finally:self.lib.leveldb_free(data)

    def batch(self,values):
        self._open();batch=self.lib.leveldb_writebatch_create()
        try:
            for key,value in values.items():
                if not isinstance(key,bytes) or (value is not None and not isinstance(value,bytes)):
                    raise TypeError('LevelDB keys and values must be bytes')
                if value is None:self.lib.leveldb_writebatch_delete(batch,key,len(key))
                else:self.lib.leveldb_writebatch_put(batch,key,len(key),value,len(value))
            error=C.c_void_p()
            self.lib.leveldb_write(self.handle,self.write,batch,C.byref(error))
            self._error(error)
        finally:self.lib.leveldb_writebatch_destroy(batch)

    def items(self):
        self._open();iterator=self.lib.leveldb_create_iterator(self.handle,self.read)
        try:
            self.lib.leveldb_iter_seek_to_first(iterator)
            while self.lib.leveldb_iter_valid(iterator):
                length=C.c_size_t()
                pointer=self.lib.leveldb_iter_key(iterator,C.byref(length));key=C.string_at(pointer,length.value)
                pointer=self.lib.leveldb_iter_value(iterator,C.byref(length));value=C.string_at(pointer,length.value)
                yield key,value
                self.lib.leveldb_iter_next(iterator)
            error=C.c_void_p();self.lib.leveldb_iter_get_error(iterator,C.byref(error));self._error(error)
        finally:self.lib.leveldb_iter_destroy(iterator)

    def compact(self):
        self._open();self.lib.leveldb_compact_range(self.handle,None,0,None,0)

    def close(self):
        if self.handle:self.lib.leveldb_close(self.handle);self.handle=None
        if self.read:self.lib.leveldb_readoptions_destroy(self.read);self.read=None
        if self.write:self.lib.leveldb_writeoptions_destroy(self.write);self.write=None

    def __enter__(self):return self
    def __exit__(self,*exc):self.close()
