# Native storage sources

LevelDB: BSD-3-Clause fork at https://github.com/extremeheat/leveldb-mcpe
from the unmodified `leveldb-mcpe` directory in the `leveldb-zlib` 1.2.1 npm tarball.
Tarball integrity: `sha512-nlAcWC6DscwRmB3yjuxnfrkhaCiKptYQrDO+4OtP1whUnvRpkJ152TJ5vmAZMP/shGFSbeOMOC+GErLfYcnWtA==`. Only build-independent documentation/tests were omitted.
The Node bindings are not copied or used at runtime.

zlib: upstream 1.3.1 from https://zlib.net/fossils/zlib-1.3.1.tar.gz
SHA256: `9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23`. Licence: zlib. CMake renamed the shipped static zconf.h template to zconf.h.included; the build uses the generated platform header.

Full licences are retained under vendor. Neither Amulet Core nor Amulet LevelDB is
linked, imported, vendored, required, or distributed. The C ABI wrapper is ours.
