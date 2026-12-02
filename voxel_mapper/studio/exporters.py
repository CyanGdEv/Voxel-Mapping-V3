"""Edition-independent export boundary. Never report unvalidated native exports."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

@dataclass(frozen=True)
class Block:
    x: int
    y: int
    z: int
    name: str
    states: tuple[tuple[str, str], ...] = ()
    source: str = ""
    confidence: str = "unresolved"

@dataclass(frozen=True)
class Validation:
    archive_ok: bool
    chunks_read_back: int
    block_states_ok: bool
    errors: tuple[str, ...] = ()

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

def export_validated(exporter, blocks, destination):
    artifact = exporter.write(blocks, destination)
    result = exporter.validate(artifact)
    if not result.valid:
        raise ValueError("Export validation failed: " + "; ".join(result.errors))
    return artifact
