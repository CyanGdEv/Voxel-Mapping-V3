"""Full OS MasterMap park export. Run in a private authorised environment only."""
import argparse,json,os,time
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.os_survey import acquire_gardens
from tools.merge_os_topography import merge
from tools.build_public_park import PARKS,elevation,make_reference
from tools.generate_surveyed_park import prepare,export,ID
from voxel_mapper.path_palette_recipes import RECIPES

LAYERS=("Topography_TopographicArea","Topography_TopographicLine","Topography_TopographicPoint")
def verify_os(root,bounds):
    report=json.loads((root/"acquisition-report.json").read_text())
    if report.get("bbox_bng")!=list(bounds):raise ValueError("OS extent differs from park grid")
    rows=report["layers"]
    if len(rows)!=3 or {r["type"] for r in rows}!=set(LAYERS) or not all(r["complete"] is True for r in rows):
        raise ValueError("Complete OS area, line and point layers required; OSM fallback forbidden")
    counts={}
    for row in rows:
        data=json.loads((root/(row["type"]+".geojson")).read_text())
        if data.get("crs",{}).get("properties",{}).get("name")!="EPSG:27700" or data.get("type")!="FeatureCollection":
            raise ValueError("Native OS BNG geometry required")
        ids=[f["properties"]["TOID"] for f in data["features"]]
        if len(ids)!=len(set(ids)) or len(ids)!=row["features"]:raise ValueError("OS feature inventory mismatch")
        counts[row["type"]]=len(ids)
    if min(counts.values())<=0:raise ValueError("Empty OS layer")
    return counts

def acquire_os(root,bounds,*,workers=1,cache_root=None):
    from concurrent.futures import ThreadPoolExecutor
    import hashlib,shutil,tempfile
    if not 1<=workers<=4:raise ValueError('OS workers must be 1..4')
    if not os.environ.get("OS_DATA_HUB_API_KEY"):raise ValueError("OS_DATA_HUB_API_KEY missing; no public substitution")
    root.mkdir(parents=True,exist_ok=False);root.chmod(0o700)
    # Stable 2 km BNG cells let identical and overlapping jobs reuse the same
    # complete native geometry. Each cell is acquired once and merged by TOID.
    x0,y0,x1,y1=bounds;step=250
    tiles=[(x,y,x+step,y+step) for x in range((x0//step)*step,x1,step) for y in range((y0//step)*step,y1,step)]
    cache_root=Path(cache_root) if cache_root else None
    if cache_root:
        cache_root.mkdir(parents=True,exist_ok=True);cache_root.chmod(0o700)
    def acquire_tile(pair):
        i,tile=pair
        import requests
        dest=root/("tile-"+str(i))
        cache=cache_root/(f"{tile[0]}_{tile[1]}_{tile[2]}_{tile[3]}") if cache_root else None
        if cache and cache.is_dir() and not cache.is_symlink():
            try:
                report=json.loads((cache/'acquisition-report.json').read_text())
                if report.get('bbox_bng')==list(tile) and len(report.get('layers',[]))==3 and all(r.get('complete') is True for r in report['layers']):
                    shutil.copytree(cache,dest);hit=dict(report);hit['requests_made']=0;hit['cache']='hit';return hit
            except (OSError,ValueError,TypeError):pass
        with requests.Session() as session:
            r=acquire_gardens(dest,bounds=tile,max_pages=30,request_get=session.get)
        if len(r["layers"])!=3 or not all(v["complete"] for v in r["layers"]):
            raise ValueError("OS tile incomplete; preserve cache for review, no partial export")
        if cache:
            stage=cache.with_name(cache.name+'.partial')
            if stage.exists():shutil.rmtree(stage)
            shutil.copytree(dest,stage)
            if cache.exists():shutil.rmtree(cache)
            stage.replace(cache)
        r['cache']='miss'
        return r
    with ThreadPoolExecutor(max_workers=workers) as pool:
        reports=list(pool.map(acquire_tile,enumerate(tiles)))
    (root/"tile-reports.json").write_text(json.dumps(reports,indent=2))
    summary=merge(root)
    if not summary["complete"]:raise ValueError("Incomplete merged OS inventory")
    report={"bbox_bng":list(bounds),"layers":[{"type":k,"complete":True,"features":summary["layers"][k]["unique_features"]} for k in LAYERS],
            "requests_made":summary["new_requests"],"maximum_requests":364,"licence":"OS Premium; check derived-world redistribution permissions"}
    (root/"acquisition-report.json").write_text(json.dumps(report,indent=2))
    return verify_os(root,bounds)

def path_audit(packed,source):
    """Measure OS polygon path coverage directly, not merely file presence."""
    import rasterio.features
    from voxel_mapper.park_structures import is_water
    from affine import Affine
    from shapely.geometry import shape,mapping
    from tools.generate_surveyed_park import is_bridge_feature
    meta=json.loads((packed/"park.json").read_text())
    if meta["geometry_source"]!="OS MasterMap Topography":raise ValueError("OS source required")
    with np.load(packed/"park.npz",allow_pickle=False) as data:a=dict(data)
    rows=json.loads((source/"os/Topography_TopographicArea.geojson").read_text())["features"]
    h,w=meta["shape"];tf=Affine(*meta["grid_transform"])
    path=[];protected=[];road=[];building=[];oswater=[]
    for f in rows:
        p=f["properties"];g=shape(f["geometry"]);group=str(p.get("DescriptiveGroup"))
        if not g.is_valid or g.is_empty or is_bridge_feature(p):continue
        if "Building" in group or is_water(p):
            protected.append((mapping(g),1))
            (building if "Building" in group else oswater).append((mapping(g),1))
        elif "Path" in group or "Road Or Track" in group or ("General Surface" in group and p.get("Make")=="Manmade") or ("Roadside" in group and p.get("Make")=="Manmade"):
            path.append((mapping(g),1))
            if "Road Or Track" in group:road.append((mapping(g),1))
    if not path:raise ValueError("No OS paving polygons")
    expected=rasterio.features.rasterize(path,out_shape=(h,w),transform=tf,dtype="uint8")>0
    if protected:expected &= rasterio.features.rasterize(protected,out_shape=(h,w),transform=tf,dtype="uint8")==0
    corrected=np.zeros((h,w),bool)
    extra=source/"tiger-water.geojson"
    if extra.exists():
        import rasterio
        from voxel_mapper.tiger_channel import channel_conflicts
        raster=lambda geoms,touched=False:rasterio.features.rasterize(geoms,out_shape=(h,w),transform=tf,dtype="uint8",all_touched=touched)>0 if geoms else np.zeros((h,w),bool)
        original_paths=raster(path);bmask=raster(building);wet=raster(oswater)
        wet|=raster(oswater,True)&~bmask&~original_paths
        geoms=[(f["geometry"],1) for f in json.loads(extra.read_text())["features"]]
        wet|=raster(geoms,True)&~original_paths&~bmask
        with rasterio.open(source/"ea-dtm.tif") as ds:terrain=ds.read(1,masked=True).filled(np.nan)
        corrected=channel_conflicts(raster(geoms),original_paths,raster(road),bmask,wet,terrain)
        if not np.array_equal(corrected,a.get("tiger_water_reclassified",np.zeros_like(corrected))) or not np.all(a["ground_material"][corrected]==ID["water"]):
            raise ValueError("Tiger Rock water conflict audit failed")
        expected &= ~corrected
    # Replay the supplement from complete hashed NGD sources on otherwise
    # unclaimed cells. MasterMap paving is still a strict required baseline.
    from voxel_mapper.ngd_park import load as load_ngd,structural_features,surface_masks
    ngd_layers,_=load_ngd(source)
    if ngd_layers:
        def cells(g,touched=False):
            return np.where(rasterio.features.rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,dtype="uint8",all_touched=touched)>0)
        raster=lambda geoms,touched=False:rasterio.features.rasterize(geoms,out_shape=(h,w),transform=tf,dtype="uint8",all_touched=touched)>0 if geoms else np.zeros((h,w),bool)
        op=raster(path);bm=raster(building);wet=raster(oswater)
        wet|=raster(oswater,True)&~bm&~op
        if extra.exists():wet|=raster([(f["geometry"],1) for f in json.loads(extra.read_text())["features"]],True)&~op&~bm
        wet|=corrected
        op|=np.zeros_like(op) # retain original MasterMap path mask for conflict checks
        oslines=json.loads((source/"os/Topography_TopographicLine.geojson").read_text())["features"]
        st,_=structural_features(ngd_layers,rows,oslines)
        bridge=raster([(f["geometry"],1) for f in rows+st["area"] if is_bridge_feature(f["properties"]) and shape(f["geometry"]).is_valid and not shape(f["geometry"]).is_empty],True)
        npth,nwat=surface_masks(ngd_layers,cells,op,bm,wet,bridge)
        if not np.array_equal(npth,a["ngd_path_added"]) or not np.array_equal(nwat,a["ngd_water_added"]) or not np.all(a["ground_material"][nwat]==ID["water"]):
            raise ValueError("NGD surface overlay audit failed")
        expected|=npth
    actual=np.isin(a["surface_classes"],[3,4])
    if not expected.any() or not np.array_equal(actual,expected):
        raise ValueError("OS paving polygon coverage mismatch")
    labels=a.get("surface_material_labels",np.zeros_like(actual,dtype=np.uint8))
    from voxel_mapper.surface_palettes import PALETTES,apply as apply_surface_palettes
    from voxel_mapper.material_pipeline import resolve as resolve_materials
    if "surface_material_labels" in a:
        def material_cells(g,touched=False):
            return np.where(rasterio.features.rasterize([(mapping(g),1)],out_shape=(h,w),transform=tf,dtype="uint8",all_touched=touched)>0)
        material_layers={}
        replay,_=resolve_materials(source,rows,ngd_layers,material_cells,actual,layers=material_layers)
        for name,value in material_layers.items():
            if name in a and not np.array_equal(a[name],value):raise ValueError('Material provenance replay mismatch')
        if not np.array_equal(labels,replay):raise ValueError("Material evidence replay mismatch")
    if np.any((labels!=0)&~actual):raise ValueError("Material outside mapped paving")
    for code in (3,4):
        mask=(a["surface_classes"]==code)&(labels==0)
        if not np.isin(a["ground_material"][mask],[ID[name] for name,_ in RECIPES[code]]).all():raise ValueError("OS path material overwritten")
    zz,xx=np.indices((h,w));rng=((xx.astype(np.int64)*73856093)^(zz.astype(np.int64)*19349663)^171)%100
    rendered=np.zeros_like(a["ground_material"]);apply_surface_palettes(rendered,labels,rng,ID)
    if np.any((labels!=0)&(a["ground_material"]!=rendered)):raise ValueError("Material evidence palette overwritten")
    if "transport_markings" in a:
        from voxel_mapper.transport_detail import resolve as resolve_transport
        marks=a["transport_markings"];protected=a["transport_protected"]
        mode=meta["transport_detail"]["mode"]
        replay,_=resolve_transport(source,tf,a["ground_y"],actual,a["surface_classes"]==3,protected,labels,mode=mode,ngd=ngd_layers)
        if not np.array_equal(replay,marks) or np.any((marks!=0)&(~actual|protected)):
            raise ValueError("Transport markings audit failed")
    marking_mode=meta.get("building_mode")=="markings_2d"
    if marking_mode:
        guide=meta.get("construction_guides",{})
        if meta["counts"]["wall_columns"] or meta["counts"]["roof_cells"] or guide.get("building_footprint_columns",0)<=0 or guide.get("visible_guide_columns",0)<=0:
            raise ValueError("Invalid 2D building guide export")
        if np.any(a["guide_block"][actual]) or np.any(a["guide_block"][a["surface_classes"]==5]):
            raise ValueError("Construction guide overwrites paving or water")
        ride=a["guide_ride_y"]!=-32768
        from voxel_mapper.construction_guides import flat_ride_planes
        expected_y,planes=flat_ride_planes(a["guide_ride_mask"],a["ground_y"],boundary=a["boundary_top"],bridge=a["bridge_y"])
        if guide.get("roof_profiles_enabled") is not False or "guide_roof_height_half_m" in a or not np.array_equal(expected_y,a["guide_ride_y"]) or guide.get("ride_planes")!=planes or not np.all(a["guide_ride_y"][ride]>=a["ground_y"][ride]+10) or np.any(ride&~a["guide_ride_mask"]):
            raise ValueError("Invalid raised ride guide")
    if meta.get("strict_public_inspection") or "wall_columns" not in meta["counts"] or (not marking_mode and meta["counts"]["wall_columns"]<=0):
        raise ValueError("Unexpected diagnostic-only geometry")
    return {"expected_os_paving_cells":int(expected.sum()),"actual_paving_cells":int(actual.sum()),"missing_os_paving_cells":0,"extra_paving_cells":0,"evidence_reclassified_water_cells":int(corrected.sum()),
            "wall_columns":meta["counts"]["wall_columns"],"roof_cells":meta["counts"]["roof_cells"],"forest_generation":meta.get("forest_generation"),
            "material_accuracy_verified":False,"geometry_accuracy_verified":False}

def run(park,source,output,fetch_os=False,*,reuse_sources=False,source_cache_report=None,prior_world=None,prior_report=None,progress=None,terrain_preview=None,public_elevation_cache=None,public_os_cache=None,public_landcover_cache=None,lidar_materials=False,public_lidar_cache=None,reviewed_materials=None,registered_rgb=None,registered_rgb_receipt=None,material_completion=False,extra_material_sources=False,expanded_lidar=False,connected_materials=False,lidar_calibration=False,explicit_material_areas=False,trees_enabled=False,premium_os_cache=None,preview_callback=None):
    from concurrent.futures import ThreadPoolExecutor
    started=time.perf_counter();timings={};public_cache_results={};premium_cache_results={}
    emit=progress or (lambda stage:None)
    acquisition_workers=int(os.environ.get('VOXEL_OS_WORKERS','2'))
    if not 1<=acquisition_workers<=4:raise ValueError('OS workers must be 1..4')
    if output.exists():raise ValueError("Fresh output required")
    config={**PARKS[park],"geometry_source":"OS","building_material_styles":False,"building_mode":"markings_2d","transport_detail":"advanced","forest_generation":{"enabled":bool(trees_enabled),"seed":7310,"renderer":"hybrid"}}
    config['material_completion']=bool(material_completion)
    config['extra_material_sources']=bool(extra_material_sources)
    config['connected_materials']=bool(connected_materials)
    config['lidar_calibration']=bool(lidar_calibration)
    config['explicit_material_areas']=bool(explicit_material_areas)
    bounds=config["bounds_bng"];source.mkdir(parents=True,exist_ok=True)
    if fetch_os and reuse_sources:raise ValueError('Cannot fetch and reuse sources together')
    if premium_os_cache is not None and (reuse_sources or not fetch_os):raise ValueError('Automatic premium cache requires acquisition mode')
    def timed_task(name, fn, *args, **kwargs):
        t=time.perf_counter();emit(name+'_start')
        try:
            return fn(*args,**kwargs)
        finally:
            timings[name+'_s']=time.perf_counter()-t
            emit(name+'_end')
    def base_os():
        if fetch_os:
            if premium_os_cache is None:acquire_os(source/"os",bounds,workers=acquisition_workers,cache_root=public_os_cache)
            else:premium_cache_results["mastermap"]=premium_os_cache.acquire(source/"os","os",lambda:acquire_os(source/"os",bounds,workers=acquisition_workers,cache_root=public_os_cache))
        return verify_os(source/"os",bounds)
    def base_elevation(surface):
        path=source/("ea-dsm.tif" if surface else "ea-dtm.tif")
        if not path.exists():
            if reuse_sources:raise ValueError("Cached elevation missing")
            if public_elevation_cache is None:
                elevation(bounds,source,surface)
            else:
                from voxel_mapper.public_elevation_cache import acquire_cached
                public_cache_results[path.name]=acquire_cached(public_elevation_cache,source,bounds,surface,elevation,max_age_days=3650)
    emit('base_acquisition')
    # One OS task (bounded internal tile workers) and two independent EA tasks.
    with ThreadPoolExecutor(max_workers=3) as pool:
        main=pool.submit(timed_task,'os_mastermap',base_os)
        elev=[pool.submit(timed_task,'ea_dsm' if surface else 'ea_dtm',base_elevation,surface) for surface in (False,True)]
        # Reveal usable terrain as soon as DTM is ready. Do not wait for the
        # slower geometry provider before presenting the user's first preview.
        elev[0].result()
        if terrain_preview is not None:terrain_preview(source/"ea-dtm.tif",bounds)
        elev[1].result()
        inventory=main.result()
    timings["base_acquisition_s"]=time.perf_counter()-started
    emit('base_acquisition_complete')
    import rasterio
    from rasterio.transform import from_bounds
    x0,y0,x1,y1=bounds
    for name in ("ea-dtm.tif","ea-dsm.tif"):
        with rasterio.open(source/name) as f:
            if f.crs is None or f.crs.to_epsg()!=27700 or f.shape!=(y1-y0,x1-x0) or f.transform!=from_bounds(*bounds,x1-x0,y1-y0):
                raise ValueError("OS and LiDAR grids differ")
    if (source/"config.json").exists():
        existing=json.loads((source/"config.json").read_text())
        if existing.get("bounds_bng")!=bounds or existing.get("park")!=config["park"]:raise ValueError("Source configuration differs")
    if reviewed_materials is not None:
        import shutil
        target=source/'materials';target.mkdir(exist_ok=True)
        shutil.copyfile(reviewed_materials,target/'reviewed-materials.json')
    if registered_rgb is not None:
        import shutil
        target=source/'materials';target.mkdir(exist_ok=True)
        shutil.copyfile(registered_rgb,target/'registered-rgb.tif')
        shutil.copyfile(registered_rgb_receipt,target/'registered-rgb.json')
    stage=time.perf_counter();emit('supplement_acquisition')
    if not reuse_sources:
        from voxel_mapper.bathymetry import discover
        from voxel_mapper.ngd_park import acquire as acquire_ngd
        from voxel_mapper.material_pipeline import collect as collect_materials
        from tools.acquire_ride_guides import acquire as acquire_ride_guides
        def ngd_sources():
            if premium_os_cache is None:return acquire_ngd(source,bounds,workers=acquisition_workers,progress=emit)
            premium_cache_results['ngd']=premium_os_cache.acquire(source/'ngd','ngd',lambda:acquire_ngd(source,bounds,workers=acquisition_workers,progress=emit))
        def wet_catalogue():
            bathy=source/'bathymetry';bathy.mkdir(exist_ok=True)
            (bathy/'catalogue.json').write_text(json.dumps(discover(bounds),indent=2))
        def osm_sources():
            # Both OSM calls use the same datum-grid installer; keep them serial.
            if park=="chessington":
                from tools.acquire_tiger_water import acquire
                acquire(source)
            acquire_ride_guides(source,bounds)
        def landcover_context():
            from pyproj.transformer import TransformerGroup
            from voxel_mapper.landcover import collect_cached
            group=TransformerGroup(27700,4326,always_xy=True,allow_ballpark=False)
            if not group.best_available or not group.transformers:raise ValueError('Accurate BNG-to-land-cover bounds conversion is unavailable')
            bbox=list(group.transformers[0].transform_bounds(*bounds,densify_pts=21))
            return collect_cached(bbox,{'year':2025},source/'landcover',public_landcover_cache or source/'landcover-cache')
        def habitat_context():
            from voxel_mapper.habitat_context import acquire
            return acquire(bounds,source,source/'habitat-cache')
        def ea_vegetation_context():
            from voxel_mapper.habitat_context import acquire_vegetation
            return acquire_vegetation(bounds,source,public_lidar_cache)
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs=[pool.submit(timed_task,'os_ngd',ngd_sources),
                  pool.submit(timed_task,'material_evidence',collect_materials,source,park),
                  pool.submit(timed_task,'bathymetry',wet_catalogue),pool.submit(timed_task,'osm_guides',osm_sources),
                  pool.submit(timed_task,'landcover_context',landcover_context),
                  pool.submit(timed_task,'natural_england_habitats',habitat_context),
                  pool.submit(timed_task,'ea_vegetation_context',ea_vegetation_context)]
            if lidar_materials:
                from voxel_mapper.lidar_material import acquire as acquire_intensity
                jobs.append(pool.submit(timed_task,'lidar_intensity',acquire_intensity,source,bounds,public_lidar_cache))
            if extra_material_sources:
                from voxel_mapper.extra_material_sources import acquire_overture,acquire_geograph
                jobs.append(pool.submit(timed_task,'overture_surfaces',acquire_overture,source,bounds))
                jobs.append(pool.submit(timed_task,'geograph_metadata',acquire_geograph,source,bounds))
            if expanded_lidar:
                from voxel_mapper.lidar_survey_expansion import acquire as acquire_expanded_lidar
                jobs.append(pool.submit(timed_task,'expanded_lidar',acquire_expanded_lidar,source,bounds))
            for f in jobs:f.result()
    timings["supplement_acquisition_s"]=time.perf_counter()-stage
    emit("supplement_acquisition_complete")
    (source/"config.json").write_text(json.dumps(config,indent=2))
    output.mkdir(parents=True);output.chmod(0o700)
    stage=time.perf_counter();emit("reconstruction");packed=output/"packed";metadata=prepare(source,packed)
    from voxel_mapper.habitat_context import crop_vegetation
    metadata['ea_vegetation_context']=crop_vegetation(source,packed)
    (packed/'park.json').write_text(json.dumps(metadata,indent=2))
    timings["reconstruction_s"]=time.perf_counter()-stage
    stage=time.perf_counter();emit("source_audit");audit=path_audit(packed,source)
    timings["source_audit_s"]=time.perf_counter()-stage
    if not trees_enabled and (metadata.get("trees_enabled") is not False or metadata["counts"]["canopy_columns"] or metadata["counts"]["procedural_trunks"]):
        raise ValueError("Tree-free inspection required")
    if trees_enabled and (metadata.get("trees_enabled") is not True or not metadata.get("forest_generation")):
        raise ValueError("Required hybrid forest generation failed")
    if not metadata.get("structures",{}).get("layer_columns"):
        raise ValueError("Separate structure audit required")
    if preview_callback is not None:
        emit("preparing real voxel preview");preview_callback(packed)
    stage=time.perf_counter();emit("native_reference");ref=make_reference(output/"native-reference")
    timings["native_reference_s"]=time.perf_counter()-stage
    stage=time.perf_counter()
    result=export(packed,output/(park+"-os.mcworld"),output/"native",ref,prior_world=prior_world,prior_report=prior_report,progress=emit)
    report={"os_inventory":inventory,"paving_audit":audit,"archive_roundtrip_passed":result["archive_roundtrip_passed"],
            "chunks":result["chunks"],"output_sha256":result["output_sha256"],"limitations":result["limitations"]}
    report["source_reuse"]=source_cache_report or {"status":"fresh","os_mastermap_requests":json.loads((source/"os/acquisition-report.json").read_text()).get("requests_made"),"ngd_requests":metadata["ngd"]["acquisition"].get("requests")}
    timings["native_export_s"]=time.perf_counter()-stage
    report["incremental_chunks"]=result["incremental_chunks"]
    report["public_elevation_cache"]=public_cache_results
    report["premium_os_cache"]=premium_cache_results
    if premium_cache_results:
        report["source_reuse"]={"status":"automatic_premium_cache","os_mastermap_requests":premium_cache_results["mastermap"]["requests"],"ngd_requests":premium_cache_results["ngd"]["requests"]}
    report["performance"]={"acquisition_workers":acquisition_workers,"native":result["performance"],"stages_s":{k:round(v,3) for k,v in timings.items()}}
    for key in ("park","shape","bounds_bng","grid_transform","vertical_offset_m"):report[key]=result[key]
    report["construction_guides"]=metadata["construction_guides"]
    report["ride_guide_source"]=metadata["ride_guide_source"]
    report["structures"]=metadata["structures"]
    report["material_evidence"]=metadata["material_evidence"]
    report["transport_detail"]=metadata["transport_detail"]
    report["bathymetry"]=metadata["bathymetry"]
    report["ngd"]=metadata["ngd"]
    # Store the independent 2D layers in a compact private companion payload.
    # Independent building and ride masks retain any withheld overlaps.
    with np.load(packed/"park.npz",allow_pickle=False) as a:
        np.savez_compressed(output/"construction-guides.npz",building=a["guide_building_block"],ride=a["guide_ride_mask"],ride_y=a["guide_ride_y"],visible=a["guide_block"])
        if material_completion or connected_materials:
            from voxel_mapper.material_completion import render_preview
            labels=a["surface_material_labels"];prov=a["material_provenance"];paths=np.isin(a["surface_classes"],[3,4])
            np.savez_compressed(output/"material-coverage.npz",labels=labels,provenance=prov,support_distance_m=a["material_support_distance"],paving=paths,surface_constraint=a.get("material_surface_constraint",np.zeros_like(labels)),gap_priority=a.get("material_gap_priority",np.zeros_like(labels)))
            render_preview(output/"material-preview.png",labels,paths,prov)
    guide_meta={"shape":metadata["shape"],"grid_transform":metadata["grid_transform"],"crs":metadata["crs"],"palette":metadata["native_palette"],"legend":metadata["construction_guides"]["legend"],"payload_sha256":sha(output/"construction-guides.npz")}
    (output/"construction-guides.json").write_text(json.dumps(guide_meta,indent=2))
    report["trees_enabled"]=metadata["trees_enabled"]
    report["water_features"]=metadata["water_features"]
    report["tiger_water_reclassified_cells"]=metadata["tiger_water_reclassified_cells"]
    report["tiger_water_source"]=metadata.get("tiger_water_source",{})
    report["raw_vegetation_guide"]=metadata.get("raw_vegetation_guide",{})
    report["canopy_context"]=metadata.get("canopy_context",{})
    report["procedural_material_mapping"]=metadata.get("procedural_material_mapping",{})
    report["hedgerow_geometry"]=metadata.get("hedgerow_geometry",{})
    from voxel_mapper.uk_data_sources import inventory as uk_source_inventory
    report["uk_source_inventory"]=uk_source_inventory()
    emit("verified")
    report["performance"]["total_s"]=round(time.perf_counter()-started,3)
    (output/"private-export-report.json").write_text(json.dumps(report,indent=2))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--park",choices=PARKS,required=True);p.add_argument("--source",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--fetch-os",action="store_true",help="Use configured premium key, up to 364 bounded requests per park")
    p.add_argument("--authorised-private-use",action="store_true",help="Confirm OS data use and derived export are authorised under account terms")
    a=p.parse_args()
    if not a.authorised_private_use:p.error("Authorised private OS use must be confirmed")
    if os.environ.get("GITHUB_ACTIONS")=="true":
        # The workflow independently gates private repositories and explicit
        # licence/quota confirmation. Do not enable export on public runners.
        try:
            event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
            private=event["repository"]["private"] is True
        except (OSError,KeyError,TypeError,ValueError):
            private=False
        if not private:p.error("Premium export requires an authorised private repository")
    print(json.dumps(run(a.park,a.source,a.output,a.fetch_os),indent=2))
