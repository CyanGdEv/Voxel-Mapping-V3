"""Standalone two-park public-source inspection builds; no private template required."""
import argparse,json,time,xml.etree.ElementTree as ET
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from pathlib import Path
import numpy as np
import requests
from voxel_mapper.public_evidence import sha
from voxel_mapper.acquisition import EA_WCS,USER_AGENT,ensure_ea_grid
from tools.prepare_osm_park_source import adapt
from tools.generate_surveyed_park import prepare,export,ID

PARKS={
 "alton-towers":{"park":"Alton Towers","bounds_bng":[406912,342896,408992,344016]},
 "chessington":{"park":"Chessington World of Adventures","bounds_bng":[516480,161664,518144,163200]}
}
def bounded_get(url,params,limit,timeout=180):
    retry=Retry(total=5,connect=3,read=0,status=5,backoff_factor=30,backoff_max=120,status_forcelist=(429,500,502,503,504),allowed_methods=("GET",),raise_on_status=False)
    session=requests.Session()
    session.mount("https://",HTTPAdapter(max_retries=retry))
    with session, session.get(url,params=params,headers={"User-Agent":USER_AGENT},stream=True,timeout=(15,timeout)) as r:
        r.raise_for_status();out=bytearray()
        for chunk in r.iter_content(1000000):
            out.extend(chunk)
            if len(out)>limit:raise ValueError("Source byte budget exceeded")
    return bytes(out)

def elevation(bounds,source,surface=False):
    import rasterio
    from rasterio.transform import from_bounds
    url=EA_WCS.replace("terrain-model-dtm","surface-model-last-return-dsm") if surface else EA_WCS
    raw=bounded_get(url,{"service":"WCS","version":"1.0.0","request":"GetCapabilities"},4000000,45)
    root=ET.fromstring(raw);ns={"wcs":"http://www.opengis.net/wcs"}
    choices=[e.text for e in root.findall(".//wcs:CoverageOfferingBrief/wcs:name",ns) if e.text and "Elevation" in e.text and "Hillshade" not in e.text]
    if len(choices)!=1:raise ValueError("Unique EA elevation coverage required")
    path=source/("ea-dsm.tif" if surface else "ea-dtm.tif")
    params={"service":"WCS","version":"1.0.0","request":"GetCoverage","coverage":choices[0],"crs":"EPSG:27700","bbox":",".join(map(str,bounds)),"format":"GeoTIFF","resx":1,"resy":1}
    path.write_bytes(bounded_get(url,params,100000000))
    x0,y0,x1,y1=bounds
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.count!=1 or ds.shape!=(y1-y0,x1-x0) or ds.transform!=from_bounds(*bounds,x1-x0,y1-y0):
            raise ValueError("EA source does not match exact native grid")
        a=ds.read(1,masked=True);valid=np.isfinite(a.astype(float).filled(np.nan))
        if not surface and not valid.all():raise ValueError("Incomplete terrain; no synthetic terrain fallback")
    return {"url":url,"params":params,"sha256":sha(path),"finite_fraction":float(valid.mean()),"datum":"ODN","date":"Composite survey epochs vary by location"}

def acquire(park,source,*,config_override=None,datum_cache=None):
    from pyproj.transformer import TransformerGroup
    config={**(PARKS[park] if config_override is None else config_override),"geometry_source":"OSM","building_material_styles":False,"forest_generation":{"enabled":False}}
    source.mkdir(parents=True,exist_ok=False)
    bounds=config["bounds_bng"]
    if datum_cache is not None:
        import shutil
        from studio.geography import GRID_NAME
        (source/"proj-grids").mkdir()
        shutil.copyfile(Path(datum_cache)/"proj-grids"/GRID_NAME,source/"proj-grids"/GRID_NAME)
    grid=ensure_ea_grid(source)
    if grid["status"]!="downloaded":raise ValueError("OSTN15 unavailable")
    group=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
    if not group.best_available or not group.transformers or not 0<=group.transformers[0].accuracy<=1:raise ValueError("Accurate BNG transform required")
    bbox=group.transformers[0].transform_bounds(*bounds,densify_pts=21)
    # Core OSM map endpoint returns referenced nodes for intersecting ways.
    # No nominal widths are accepted below; incomplete relations are withheld.
    raw=bounded_get("https://api.openstreetmap.org/api/0.6/map",{"bbox":",".join(map(str,bbox))},50000000,120)
    root=ET.fromstring(raw)
    if root.tag!="osm" or root.find("error") is not None:raise ValueError("Invalid OSM extract")
    xml=source/"osm.xml";xml.write_bytes(raw)
    # Withhold all relations whose member ways or member nodes are absent.
    nodes={n.attrib["id"] for n in root.findall("node")}
    ways={w.attrib["id"] for w in root.findall("way") if all(n.attrib["ref"] in nodes for n in w.findall("nd"))}
    for r in list(root.findall("relation")):
        if any(m.attrib["type"]!="way" or m.attrib["ref"] not in ways for m in r.findall("member")):root.remove(r)
    cleaned=source/"osm-complete-relations.xml";ET.ElementTree(root).write(cleaned,encoding="utf-8")
    if config_override is not None:
        from studio.geography import accurate_transformer
        projector=accurate_transformer()
        if projector is None:raise ValueError("Accurate OSM transform unavailable")
        adapt(source,cleaned,source/"mapping",projector=projector)
    else:adapt(source,cleaned,source/"mapping")
    path=source/"mapping/areas.geojson";areas=json.loads(path.read_text());before=len(areas["features"])
    # Strict mode excludes all buffered centrelines, even tagged widths: no surveyed edges.
    areas["features"]=[f for f in areas["features"] if not f["properties"]["TOID"].endswith(":corridor")]
    path.write_text(json.dumps(areas))
    report_path=source/"mapping/acquisition-report.json";report=json.loads(report_path.read_text())
    report.update(bounded_query=list(bbox),areas=len(areas["features"]),withheld_buffered_corridors=before-len(areas["features"]),source_xml_sha256=sha(xml))
    report_path.write_text(json.dumps(report,indent=2))
    sources={"mapping":report,"dtm":elevation(bounds,source),"dsm":elevation(bounds,source,True),"datum_grid":grid}
    (source/"config.json").write_text(json.dumps(config,indent=2));(source/"source-receipt.json").write_text(json.dumps(sources,indent=2))
    return sources

def strict_derivative(packed,source,output):
    import rasterio
    from voxel_mapper.raw_preview import height_indices
    meta=json.loads((packed/"park.json").read_text())
    with np.load(packed/"park.npz",allow_pickle=False) as f:a=dict(f)
    # Ground and mapped polygon surfaces remain; inferred vertical objects are withheld.
    old={k:int(np.count_nonzero(a[k]!=-32768)) for k in ("roof_y","wall_top","boundary_top","canopy_y","trunk_top")}
    with rasterio.open(source/"ea-dsm.tif") as f:dsm=f.read(1,masked=True).filled(np.nan)
    with rasterio.open(source/"ea-dtm.tif") as f:dtm=f.read(1,masked=True).filled(np.nan)
    # Only actual DSM samples on mapped building footprints; a DSM return is
    # not a certified roof, so use a separate diagnostic surface marker.
    eligible=(a["roof_y"]!=-32768)&np.isfinite(dsm)&(dsm-dtm>=2)&(dsm-dtm<=50)
    a["roof_y"][:]=-32768;a["roof_half"][:]=False
    a["roof_y"][eligible]=height_indices(dsm,meta["vertical_offset_m"])[eligible]
    for k in ("wall_top","boundary_top","canopy_y","trunk_top"):a[k][:]=-32768
    a["seam_low"][:]=-32768;a["seam_low"][eligible]=a["roof_y"][eligible]
    a["step_slabs"][:]=False;a["lowcover"][:]=0
    for k in ("fence_top","rock_top","retaining_top","unknown_boundary_top","bridge_y","bridge_half"):a.pop(k,None)
    for k in list(a):
        if k.startswith(("forest_","style_","detail_","opening_","material_","measured_")):del a[k]
    output.mkdir(parents=True,exist_ok=False);np.savez_compressed(output/"park.npz",**a)
    meta["payload_sha256"]=sha(output/"park.npz")
    meta["strict_public_inspection"]={"withheld_previous_inferred_columns":old,"observed_dsm_building_surface_cells":int(eligible.sum()),"unsupported_ride_blocks_added":0,"source_receipt_sha256":sha(source/"source-receipt.json")}
    for k in ("wall_columns","boundary_columns","canopy_columns","procedural_trunks","step_slab_cells"):meta["counts"][k]=0
    meta["counts"]["roof_cells"]=int(eligible.sum())
    meta["building_features"]=[{**r,"status":"documentary_footprint_only_DSM_surface_inspection"} for r in meta["building_features"]]
    meta["geometry_inference"]=True
    meta["limitations"]=["Public-source inspection, not a complete as-built reconstruction. OSM mapped polygons, no buffered path centreline corridors.","DSM samples within mapped building envelopes rendered as white inspection surface blocks; classification and roof semantics not independently verified. No wall extrusion, foliage templates, bridge decks or ride reconstruction.","Ground recipes and water surface use existing class placeholders; materials and depth not physically verified.","Artificial stone backing for playable ground, not surveyed geology. OSM and EA dates differ. Minecraft client untested."]
    (output/"park.json").write_text(json.dumps(meta,indent=2))
    return meta

def make_reference(path):
    import amulet
    from amulet.level.formats.leveldb_world.format import LevelDBFormat
    from amulet.api.block import Block
    from voxel_mapper.bedrock_patch import snapshot
    wrapper=LevelDBFormat(str(path));wrapper.create_and_open("bedrock",(1,21,120));wrapper.save();wrapper.close()
    (path/"levelname.txt").write_text("Voxel Mapper native reference",encoding="utf-8")
    if not LevelDBFormat.is_valid(str(path)):raise ValueError("Native reference metadata not recognised")
    world=amulet.load_level(str(path));dim="minecraft:overworld"
    try:
        chunk=world.create_chunk(0,0,dim)
        block=world.translation_manager.get_version("bedrock",(1,21,120)).block.to_universal(Block("minecraft","stone"))[0]
        chunk.blocks[0,70,0]=chunk.block_palette.get_add_block(block)
        chunk.changed=True;world.save()
    finally:world.close()
    records=snapshot(path)
    if not any(len(k)==10 and k[8]==47 and k[:8]+b"\x2b" in records for k in records):raise ValueError("Native reference generation failed")
    return path

def run(park,root,*,preview_callback=None):
    if root.exists():raise ValueError("Fresh output root required")
    root.mkdir(parents=True);source=root/"source"
    times={};start=time.monotonic();acquire(park,source);times["acquisition_s"]=time.monotonic()-start
    start=time.monotonic();prepare(source,root/"staging");strict_derivative(root/"staging",source,root/"packed");times["prepare_s"]=time.monotonic()-start
    if preview_callback is not None:preview_callback(root/"packed",root)
    return resume(park,root,times)

def resume(park,root,times=None):
    times=dict(times or {});packed=root/"packed";meta=json.loads((packed/"park.json").read_text())
    config=PARKS[park];x0,y0,x1,y1=config["bounds_bng"]
    if meta["park"]!=config["park"] or meta["bounds_bng"]!=config["bounds_bng"] or meta["shape"]!=[y1-y0,x1-x0] or meta["crs"]!="EPSG:27700" or meta["grid_transform"]!=[1,0,x0,0,-1,y1] or meta["payload_sha256"]!=sha(packed/"park.npz") or not meta.get("strict_public_inspection"):
        raise ValueError("Recovered packed park identity or grid mismatch")
    if sha(root/"source/source-receipt.json")!=meta["strict_public_inspection"]["source_receipt_sha256"]:raise ValueError("Recovered source receipt differs")
    start=time.monotonic();ref=make_reference(root/"native-reference")
    result=export(root/"packed",root/(park+".mcworld"),root/"native",ref);times["export_and_readback_s"]=time.monotonic()-start
    summary={"park":park,"timings":times,"output_sha256":result["output_sha256"],"chunks":result["chunks"],"full_volume_voxels_checked":result["full_volume_voxels_checked"],"archive_roundtrip_passed":result["archive_roundtrip_passed"],"limitations":result["limitations"]}
    (root/"summary.json").write_text(json.dumps(summary,indent=2));return summary
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--park",choices=PARKS,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--resume-packed",action="store_true",help="Reuse hash-checked prior packed geometry and source receipt")
    a=p.parse_args();print(json.dumps(resume(a.park,a.output) if a.resume_packed else run(a.park,a.output),indent=2))
