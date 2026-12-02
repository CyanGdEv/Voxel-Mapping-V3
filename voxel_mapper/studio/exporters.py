"""Edition-independent export boundary. Never report unvalidated native exports."""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
import tempfile
import os

@dataclass(frozen=True)
class Block:
    x: int
    y: int
    z: int
    name: str
    states: tuple[tuple[str, str], ...] = ()
    source: str = ""
    confidence: str = "unresolved"
    priority: int = 0

@dataclass(frozen=True)
class Validation:
    archive_ok: bool
    chunks_read_back: int
    block_states_ok: bool
    errors: tuple[str, ...] = ()
    blocks_read_back: int = 0

    @property
    def valid(self):
        return self.archive_ok and self.chunks_read_back > 0 and self.block_states_ok and not self.errors

class Exporter(Protocol):
    def write(self, blocks, destination: Path) -> Path: ...
    def validate(self, destination: Path) -> Validation: ...

# Only explicitly known translations may pass this boundary. No silent fallback.
REGISTRY = {
    "stone": {"java": ("minecraft:stone", {}), "bedrock": ("minecraft:stone", {"stone_type": "stone"})},
    "grass_block": {"java": ("minecraft:grass_block", {"snowy": "false"}), "bedrock": ("minecraft:grass_block", {})},
}

def translate(block, edition):
    if edition == "java":
        from .palette import java_state
        return java_state(block.name, block.states)
    if block.states or block.name not in REGISTRY or edition not in REGISTRY[block.name]:
        raise ValueError(f"Unverified block translation: {block.name} ({edition})")
    return REGISTRY[block.name][edition]

class PendingNativeExporter:
    def __init__(self, edition):
        if edition not in ("java", "bedrock"):
            raise ValueError("Unknown edition")
        self.edition = edition

    def write(self, blocks, destination):
        raise NotImplementedError(f"{self.edition} native chunk writer and readback are not implemented")

    def validate(self, destination):
        return Validation(False, 0, False, ("Native exporter unavailable",))

def export_validated(exporter, blocks, destination, on_validated=None):
    """Publish only a validated result. Existing destinations are never replaced."""
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("Export destination already exists; choose a new name")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".voxel-export-", dir=destination.parent) as temp:
        staging = Path(temp) / destination.name
        artifact = exporter.write(blocks, staging)
        result = exporter.validate(artifact)
        if not result.valid:
            raise ValueError("Export validation failed: " + "; ".join(result.errors))
        getattr(exporter, "checkpoint", lambda: None)()
        if destination.exists():
            raise FileExistsError("Export destination was created during validation")
        # Both paths are on the same filesystem. Consumers never see partial chunks.
        if artifact.is_file() and os.name != "nt":
            # link() atomically fails if another exporter published this ZIP.
            os.link(artifact, destination)
            artifact.unlink()
        else:
            # Windows rename refuses an existing destination. Native world
            # directories are nonempty, so POSIX also refuses to replace them.
            os.rename(artifact, destination)
        if on_validated:
            on_validated(result)
    return destination
