"""Extract confirmed wool supervision using the isolated native Bedrock runtime."""
import argparse
import json
from pathlib import Path
from voxel_mapper.structure_labels import extract_markers


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('marked','baseline','raw-packed','meanings','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();print(json.dumps(extract_markers(a.marked,a.baseline,a.raw_packed,a.output,confirmed=json.loads(a.meanings.read_text())),indent=2))
