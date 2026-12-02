"""Disk-backed composition: memory usage is bounded by one chunk, not the world."""
import hashlib
import json
import sqlite3
from pathlib import Path
from .palette import FEATURE_PALETTE, java_state


def fingerprint(rows):
    digest = hashlib.sha256()
    count = 0
    for x, y, z, name, states in sorted(rows, key=lambda row: row[:3]):
        digest.update((json.dumps([x, y, z, name, dict(sorted(states.items()))], separators=(",", ":"), sort_keys=True)+"\n").encode())
        count += 1
    return count, digest.hexdigest()


class BlockStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE blocks(x INTEGER,y INTEGER,z INTEGER,cx INTEGER,cz INTEGER,
            name TEXT,states TEXT,source TEXT,confidence TEXT,priority INTEGER,
            PRIMARY KEY(x,y,z)) WITHOUT ROWID""")
        self.db.execute("CREATE INDEX chunks ON blocks(cx,cz)")
        self.records = 0

    def close(self):
        self.db.close()

    def insert(self, blocks, checkpoint=lambda: None):
        try:
            for block in blocks:
                if any(isinstance(v, bool) or not isinstance(v, int) for v in (block.x, block.y, block.z)):
                    raise ValueError("Block coordinates must be integers")
                if not (-30000000 <= block.x < 30000000 and -30000000 <= block.z < 30000000 and -64 <= block.y < 320):
                    raise ValueError("Block is outside Minecraft world limits; scale is never compressed")
                name, states = java_state(block.name, block.states)
                self.db.execute("""INSERT INTO blocks VALUES(?,?,?,?,?,?,?,?,?,?)
                  ON CONFLICT(x,y,z) DO UPDATE SET name=excluded.name,states=excluded.states,
                    source=excluded.source,confidence=excluded.confidence,priority=excluded.priority
                  WHERE excluded.priority >= blocks.priority""",
                  (block.x,block.y,block.z,block.x//16,block.z//16,name,json.dumps(states,sort_keys=True),block.source,block.confidence,block.priority))
                self.records += 1
                if self.records % 4096 == 0:
                    checkpoint()
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        if not self.records:
            raise ValueError("Cannot export an empty world")
        checkpoint()

    def chunks(self):
        yield from self.db.execute("SELECT DISTINCT cx,cz FROM blocks ORDER BY cx,cz")

    def rows(self, cx, cz):
        return [(x,y,z,name,json.loads(states)) for x,y,z,name,states in self.db.execute(
            "SELECT x,y,z,name,states FROM blocks WHERE cx=? AND cz=? ORDER BY x,y,z", (cx,cz)) if name != 'minecraft:air']

    def spawn(self):
        value=self.db.execute("SELECT x,y,z FROM blocks WHERE name NOT IN ('minecraft:air','minecraft:water','minecraft:short_grass') ORDER BY y DESC,x,z LIMIT 1").fetchone()
        if value is None:
            value=self.db.execute("SELECT x,y,z FROM blocks WHERE name!='minecraft:air' ORDER BY y DESC,x,z LIMIT 1").fetchone()
        if value is None:
            raise ValueError("Cannot export an air-only world")
        x,y,z=value
        return x,min(319,y+2),z

    def provenance(self):
        return {"input_records":self.records,"unique_positions":self.db.execute("SELECT count(*) FROM blocks").fetchone()[0],
                "source_counts":dict(self.db.execute("SELECT source,count(*) FROM blocks GROUP BY source")),
                "confidence_counts":dict(self.db.execute("SELECT confidence,count(*) FROM blocks GROUP BY confidence")),
                "composition":"Higher feature priority wins; last input record wins ties"}


def voxel_blocks(path, metadata, checkpoint=lambda: None):
    """Map metre voxels to native block cells; preserve height differences and north.

    First pass measures height. Export applies a disclosed vertical offset only,
    placing minimum Y at 64 where possible, with a 2-block spawn headroom reserve.
    """
    from .exporters import Block
    low,high=None,None
    with Path(path).open("rb") as stream:
        for index,line in enumerate(stream):
            record=json.loads(line)
            y=record["y"]
            if not isinstance(y,int) or isinstance(y,bool):
                raise ValueError("Voxel height must be an integer")
            low=y if low is None else min(low,y)
            high=y if high is None else max(high,y)
            if index%4096 == 0:checkpoint()
    if low is None:
        raise ValueError("Cannot export an empty voxel stream")
    if high-low > 381:
        raise ValueError("Vertical extent exceeds the native world height with spawn headroom; split the area")
    offset=min(64-low,317-high)
    metadata.update({"voxel_size_m":1,"vertical_offset_blocks":offset,"source_y_range":[low,high],
                     "axes":"Minecraft X=east, Y=up, Z=south; z_native=-z_source-1",
                     "material_policy":"Feature-kind palette v1; all assigned materials are inferred",
                     "feature_palette":{k:{"block":v[0],"priority":v[1]} for k,v in FEATURE_PALETTE.items()}})
    source_digest=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for index,line in enumerate(stream):
            source_digest.update(line)
            record=json.loads(line)
            if record["kind"] not in FEATURE_PALETTE:
                raise ValueError("No explicit export palette for feature kind: "+record["kind"])
            name,priority=FEATURE_PALETTE[record["kind"]]
            yield Block(record["x"],record["y"]+offset,-record["z"]-1,name,
                        source=record.get("source",""),confidence="inferred",priority=priority)
            if index%4096 == 0:checkpoint()

    actual_digest=source_digest.hexdigest()
    if metadata.get("source_voxel_sha256",actual_digest)!=actual_digest:
        raise ValueError("Voxel evidence checksum changed before export completed")
    metadata["source_voxel_sha256"]=actual_digest
