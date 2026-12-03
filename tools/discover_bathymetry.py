"""Run public bathymetric catalogue checks without premium credentials."""
import json
from pathlib import Path
from voxel_mapper.bathymetry import PARKS,SOURCES,discover
def main():
    out=Path("bathymetry-discovery");out.mkdir(exist_ok=True)
    report={"source_registry":SOURCES,"parks":{name:discover(bounds) for name,bounds in PARKS.items()}}
    (out/"catalogue-report.json").write_text(json.dumps(report,indent=2))
    for name,r in report["parks"].items():print(name,r["status"],len(r["tiles"]))
if __name__=="__main__":main()
