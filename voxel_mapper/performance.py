"""Lossless bounded pipeline scheduling and integer palette indexing."""
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from functools import lru_cache
import os,struct,tempfile,time
import numpy as np
from voxel_mapper.incremental_chunks import digest

def worker_count(requested=None):
    if requested is None:requested=int(os.environ.get("VOXEL_CHUNK_WORKERS","4"))
    if not 1<=requested<=16:raise ValueError("Chunk workers must be 1..16")
    return min(requested,os.cpu_count() or 1)

def ordered_bounded(fn,items,workers):
    """At most 2*workers results in flight, stable ordering and exception propagation."""
    if workers<1:raise ValueError("Positive worker count required")
    if workers==1:
        for item in items:yield fn(item)
        return
    it=iter(items)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            batch=list(islice(it,workers*2))
            if not batch:break
            yield from pool.map(fn,batch)

def index_palette(section,palette_size):
    """Equivalent to sorted np.unique + inverse for bounded integer block IDs."""
    flat=section.ravel()
    if flat.dtype.kind not in "ui" or not flat.size or int(flat.min())<0 or int(flat.max())>=palette_size:raise ValueError("Invalid block IDs")
    counts=np.bincount(flat,minlength=palette_size)
    unique=np.flatnonzero(counts)
    remap=np.zeros(palette_size,np.uint32);remap[unique]=np.arange(len(unique),dtype=np.uint32)
    return unique,remap[section]

class ExpectedVolumes:
    """Temporary private disk spool; store each composed volume once.
    Retains exact original uint16 values for independently decoded native
    comparison, including unchanged chunks. No persistent plaintext cache.
    """
    def __init__(self,directory,*,max_bytes=2_500_000_000):
        self.file=tempfile.TemporaryFile(mode="w+b",dir=directory)
        self.max_bytes=max_bytes;self.bytes=0;self.count=0
    def __enter__(self):return self
    def __exit__(self,*args):self.file.close()
    def put(self,v,start):
        a=np.asarray(v,dtype="<u2",order="C");raw=a.tobytes();header=struct.pack("<iiii",start,*a.shape)
        if self.bytes+len(raw)+len(header)>self.max_bytes:raise ValueError("Expected volume spool byte budget exceeded")
        self.file.write(header);self.file.write(raw);self.bytes+=len(raw)+len(header);self.count+=1
    def rewind(self):self.file.seek(0)
    def read(self,expected_hash):
        header=self.file.read(16)
        if len(header)!=16:raise ValueError("Expected volume spool truncated")
        start,x,y,z=struct.unpack("<iiii",header)
        if x!=16 or z!=16 or not 16<=y<=400 or y%16 or start%16:raise ValueError("Expected volume spool shape invalid")
        n=x*y*z*2;raw=self.file.read(n)
        if len(raw)!=n:raise ValueError("Expected volume spool truncated")
        a=np.frombuffer(raw,dtype="<u2").reshape(x,y,z)
        if digest(a,start)!=expected_hash:raise ValueError("Expected volume spool hash mismatch")
        return a,start


def native_readback_decoder(codec,palette,*,max_entries=128):
    """Reuse only byte-identical encoded sections; compare each expected volume separately.

    The bounded, invocation-local cache contains no persistent source data.
    """
    if not 0<=max_entries<=256:raise ValueError('Invalid readback cache size')
    @lru_cache(maxsize=max_entries)
    def decode(raw):
        values,pal,tail=codec._load_palette_blocks(raw)
        mapping_ids=[]
        for entry in pal:
            matches=[i for i,p in enumerate(palette) if entry.compound==p.compound]
            if len(matches)!=1:raise ValueError('Native block name/states differ or ambiguous alias')
            mapping_ids.append(matches[0])
        actual=np.asarray(mapping_ids)[values]
        actual.setflags(write=False)
        return actual
    return decode
