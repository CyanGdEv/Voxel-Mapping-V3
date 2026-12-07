# Optional native Bedrock storage

This independently built package supplies the BSD LevelDB / zlib library used by
Voxel Mapper Studio. It has no Amulet, Node, external zlib SDK, or Python extension
ABI dependency. The Python application calls the library's typed C ABI with ctypes.
The resulting wheel is specific to its operating system and CPU architecture.

```sh
python -m pip install ./native/bedrock_storage
python -m pip wheel ./native/bedrock_storage --no-deps --wheel-dir dist
```

A C and C++ compiler is required. Windows: use an x64 Visual Studio Native Tools
prompt with the C++ desktop build tools installed. Linux: GCC/G++ or Clang. CMake
and the build backend are installed through pip build isolation. zlib is bundled
and linked statically. Linux build/readback tests passed here; Windows and macOS
builds still need verification. Do not distribute the Linux wheel as a Windows
component.

See [Bedrock setup and validation](../../docs/BEDROCK-EXPORT.md) and
[source provenance and licences](VENDOR.md).
