"""Reacquire explicit public COG/SoilGrids selections with isolated failures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from voxel_mapper.public_evidence import clip_cog,acquire_soil_wcs

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();config=json.loads(a.config.read_text())
    if a.output.exists():raise ValueError('Fresh acquisition directory required')
    a.output.mkdir(parents=True)
    def run(item):
        try:
            if item['license'] not in ('CC-BY-4.0','OGL-3.0','Copernicus-Sentinel','CC0-1.0'):raise ValueError('Reviewed open licence required')
            path=a.output/(item['id']+'.tif')
            if item['kind']=='cog':receipt=clip_cog(item['url'],config['bbox'],path)
            elif item['kind']=='soil_wcs':receipt=acquire_soil_wcs(item['property'],item['statistic'],config['bbox'],path)
            else:raise ValueError('Unsupported public raster kind')
            return {**item,**receipt,'status':'available'}
        except Exception as error:return {**item,'status':'unavailable','error':str(error).split('?')[0][:300]}
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(run,config['sources']))
    (a.output/'acquisition.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps([{k:r[k] for k in ('id','status')} for r in results],indent=2))
