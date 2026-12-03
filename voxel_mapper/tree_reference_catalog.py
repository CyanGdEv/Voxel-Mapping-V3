"""Example-based retrieval of the user's twenty verified synthetic tree styles."""
import hashlib,json,math
from functools import lru_cache
from pathlib import Path
from voxel_mapper.forest_algorithm import generate

ROOT=Path(__file__).resolve().parents[1]


def catalog(config):
    path=ROOT/config['reference_catalog'];raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=config['reference_catalog_sha256']:raise ValueError('Tree reference calibration provenance mismatch')
    return json.loads(raw)


def choose_reference(height,observed_width,config):
    rows=catalog(config)['examples']
    def error(r):return .45*abs(math.log(height/r['observed_height']))+.85*abs(math.log(max(1,observed_width)/r['observed_width']))
    return min(rows,key=lambda r:(error(r),r['id']))


def reference_info(height,observed_width,config):
    row=choose_reference(height,observed_width,config);width=min(int(observed_width),config['maximum_crown_width_m'],max(3,int(round(height*row['observed_width']/row['observed_height']))));generator_width=max(3,int(round(width*row['target_generator_width']/row['observed_width'])))
    return row,width,generator_width


@lru_cache(maxsize=512)
def _render(archetype,height,width,seed,crown_cap):
    blocks,nodes=generate((archetype,height,width),seed);limit=(crown_cap-1)/2;blocks={p:n for p,n in blocks.items()if abs(p[0])<=limit and abs(p[2])<=limit};return blocks,nodes


def render(height,observed_width,seed,config):
    row,width,generator_width=reference_info(height,observed_width,config);blocks,nodes=_render(row['generator_archetype'],height,generator_width,row['seed'],config['maximum_crown_width_m']);return blocks.copy(),nodes,width
