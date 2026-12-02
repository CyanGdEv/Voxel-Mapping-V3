"""Native C ABI resource location; no Node runtime or Python extension ABI required."""
from pathlib import Path

def library_path():
    root=Path(__file__).parent
    candidates=[p for p in root.iterdir() if p.name.startswith(('libvoxel_leveldb','voxel_leveldb')) and p.suffix in ('.so','.dylib','.dll')]
    if len(candidates)!=1:raise ImportError('Bedrock native storage library is missing or ambiguous')
    return candidates[0]
