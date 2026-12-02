"""Bounded document discovery and conservative spatial material fusion."""
import datetime,hashlib,json,re
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from collections import Counter
import numpy as np
import requests
from shapely.geometry import shape
from voxel_mapper.public_evidence import sha
from voxel_mapper.polygon_materials import OSM_MATERIALS,match_polygon_material_sources
from voxel_mapper.surface_palettes import BY_NAME,OSM_CODES,PALETTES,LABELS
GUIDES={
 "alton-towers":("alton-towers-resort",["the-gardens","towers-street","mutiny-bay","wicker-man-shop","forbidden-valley","cbeebies-land","haunted-hollow","lakeside-walk","the-towers","the-towers-area","alton-towers-resort-car-parks","alton-towers-hotel","splash-landings-hotel","enchanted-village","extraordinary-golf"]),
 "chessington":("chessington-world-of-adventures-resort",["adventure-point","land-of-the-dragons","shipwreck-coast"])}
CONTRACTORS={
 "alton-towers":[("Forbidden Valley","https://www.externalworksindex.co.uk/entry/133589/Addagrip-Terraco/Porous-resin-bound-walkway-Alton-Towers/")],
 "chessington":[("Penguin Bay","https://dcmsurfaces.com/project/chessington-adventure-park/"),("Refurbishment","https://www.kbiuk.co.uk/post/kbi-install-flexipave-and-flexistone-in-major-revamp-at-chessington-world-of-adventures"),("Elmer's Flying Jumbos","https://www.webbgroundworks.co.uk/post/chessington-world-of-adventures-elmers-flying-jumbos"),("Theme park works","https://dcsconcrete.co.uk/commercial/theme-parks-zoos/")]}
REGISTRY={
 "ecostress":{"url":"https://speclib.jpl.nasa.gov/","role":"spectral_reference_not_spatial"},
 "usgs_spectra":{"url":"https://www.usgs.gov/labs/spectroscopy-lab/science/spectral-library","role":"spectral_reference_not_spatial"},
 "urban_spectra":{"url":"https://corescholar.libraries.wright.edu/spectral_data/1/","role":"spectral_reference_not_spatial"},
 "urban_hyperspectral":{"url":"https://zenodo.org/records/10963442","role":"reference_training_only"},
 "nerc_arf":{"url":"https://nerc-arf-dan.pml.ac.uk/","role":"hyperspectral_coverage_unverified"},
 "streetsurfacevis":{"role":"labelled_training_data_lead"},
 "ea_intensity":{"url":"https://environment.data.gov.uk/dataset/2e8d0733-4f43-48b4-9e51-631c25d1b0a9","role":"uncalibrated_sensor_context"},
 "hardworks":{"role":"reviewed_georeferenced_as_built_specification"},
 "highway_asset_inventory":{"role":"local_authority_material_survey_lead"},
 "ngd_building_material":{"role":"building_context_not_paving"}}
PATTERNS={"asphalt":r"\b(?:asphalt|tarmac)\b","concrete":r"\bconcrete\b","block_paving":r"\bblock paving\b","brick":r"\bbrick(?:s| paving)?\b","stone":r"\b(?:natural stone|stone paving|sandstone|granite)\b","gravel":r"\bgravel\b","resin_bound":r"\bresin[- ]bound\b","printed_concrete":r"\b(?:printed|imprinted|stamped) concrete\b","timber":r"\b(?:timber|wooden decking|boardwalk)\b","flexipave":r"\bflexipave\b","flexistone":r"\bflexistone\b","artificial_grass":r"\bartificial grass\b","rubber":r"\brubber\b"}
class Visible(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.hide=0;self.parts=[]
    def handle_starttag(self,t,a):
        if t in ("script","style","noscript","svg"):self.hide+=1
    def handle_endtag(self,t):
        if t in ("script","style","noscript","svg"):self.hide=max(0,self.hide-1)
    def handle_data(self,d):
        if not self.hide:self.parts.append(d)
def extract_terms(html):
    p=Visible();p.feed(html);text=" ".join(" ".join(p.parts).split())
    return sorted(k for k,v in PATTERNS.items() if re.search(v,text,re.I))
def collect(source,park,get=None):
    get=get or requests.get;root=source/"materials";root.mkdir(exist_ok=True)
    slug,areas=GUIDES.get(park,("",[]))
    jobs=[("accessibility",a,f"https://www.accessable.co.uk/{slug}/access-guides/{a}") for a in areas]+[("contractor",a,u) for a,u in CONTRACTORS.get(park,[])]
    def fetch(job):
        kind,name,url=job;row={"source_kind":kind,"area":name,"url":url,"status":"unavailable","scope":"document_keyword_lead_only"}
        try:
            with get(url,timeout=(8,18),stream=True,headers={"User-Agent":"VoxelMapper research/3"},allow_redirects=True) as r:
                r.raise_for_status();data=bytearray()
                for b in r.iter_content(65536):
                    data.extend(b)
                    if len(data)>3_000_000:raise ValueError("page_budget")
                from voxel_mapper.extra_material_sources import route_observations
                html=data.decode(r.encoding or "utf-8",errors="replace")
                row.update(status="retrieved",route_observations=route_observations(html),terms=extract_terms(html),sha256=hashlib.sha256(data).hexdigest(),retrieved_date=datetime.date.today().isoformat(),final_url=r.url)
        except Exception as exc:row["reason"]=type(exc).__name__
        return row
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(fetch,jobs))
    report={"documents":rows,"reference_registry":REGISTRY,"policy":"Unregistered documents and spectral libraries cannot alter world blocks."}
    (root/"document-report.json").write_text(json.dumps(report,indent=2));return report

def resolve(source,areas,ngd,cells,paths,*,layers=None):
    root=source/"materials";doc=root/"document-report.json"
    report={"documents":json.loads(doc.read_text()) if doc.exists() else {"status":"not_acquired","reference_registry":REGISTRY},"reviewed":[]}
    evidence=[];labels=np.zeros(paths.shape,np.uint8);conflict=np.zeros_like(paths)
    osm=root/"osm-surfaces.geojson";receipt=root/"osm-surfaces-receipt.json"
    if osm.exists() and receipt.exists():
        r=json.loads(receipt.read_text())
        if r.get("status")!="available" or r.get("sha256")!=sha(osm):raise ValueError("OSM material source checksum mismatch")
        for f in json.loads(osm.read_text())["features"]:
            p=f["properties"];g=shape(f["geometry"]);mat=OSM_MATERIALS.get(p.get("surface"))
            if not g.is_valid or g.is_empty:continue
            bridge=p.get("bridge") not in (None,"no");tunnel=p.get("tunnel") not in (None,"no")
            if mat:evidence.append({"id":f["id"],"source_kind":"OSM_explicit_surface_tag","geometry":g,"material":mat,"render_code":OSM_CODES.get(p.get("surface")),"lineage_family":"OSM_lineage_unresolved","bridge":bridge,"tunnel":tunnel})
            code=OSM_CODES.get(p.get("surface"))
            if not code or not p.get("explicit_area") or bridge or tunnel or g.geom_type not in ("Polygon","MultiPolygon"):continue
            z,x=cells(g,False);use=paths[z,x];z,x=z[use],x[use]
            conflict[z,x]|=(labels[z,x]!=0)&(labels[z,x]!=code);labels[z,x]=code
    labels[conflict]=0
    provenance=np.where(labels!=0,1,0).astype(np.uint8)
    report["mapped_area_cells"]=int(np.count_nonzero(labels))
    for f in ngd.get("pathlink",[]):
        p=f["properties"];g=shape(f["geometry"])
        if g.is_valid and not g.is_empty:evidence.append({"id":f["id"],"source_kind":"OS_NGD_surface_constraint","geometry":g,"material":None,"lineage_family":"ordnance-survey","surface_constraint":p.get("surfacetype"),"bridge":bool(p.get("startgradeseparation") or p.get("endgradeseparation"))})
    path_areas=[f for f in areas if f.get("geometry") and ("Path" in str(f["properties"].get("DescriptiveGroup")) or "Road Or Track" in str(f["properties"].get("DescriptiveGroup")) or (str(f["properties"].get("DescriptiveGroup")) in ("General Surface","Roadside") and f["properties"].get("Make")=="Manmade"))]
    overture=root/"overture-surfaces.geojson";orcp=root/"overture-receipt.json"
    report["additional_sources"]={}
    for name in ("geograph-report.json","overture-receipt.json","published-intensity-catalogue.json"):
        if (root/name).exists():report["additional_sources"][name]=json.loads((root/name).read_text())
    if overture.exists() and orcp.exists():
        from voxel_mapper.extra_material_sources import OVERTURE_CODES
        r=json.loads(orcp.read_text())
        if r.get("status")!="available" or r.get("sha256")!=sha(overture):raise ValueError("Overture material source checksum mismatch")
        for f in json.loads(overture.read_text())["features"]:
            p=f["properties"];g=shape(f["geometry"]);value=p["surface"]
            if g.is_valid and not g.is_empty:evidence.append({"id":f["id"],"geometry":g,"source_kind":"Overture_surface_rule","lineage_family":"OSM_or_Overture_unresolved","material":value if value in ("gravel","metal") else None,"render_code":OVERTURE_CODES.get(value),"surface_constraint":value,"bridge":p.get("grade_uncertain",True)})
    matches=match_polygon_material_sources(path_areas,evidence) if evidence else []
    report["mapped_polygon_statuses"]=dict(Counter(m["status"] for m in matches))
    report["mapped_candidates"]=dict(Counter(m["material_candidate"] for m in matches if m["material_candidate"]))
    # Reviewed, explicit native BNG polygons only. No inferred buffers from
    # contractor area names, survey descriptions, or path centreline tags.
    manifest=root/"reviewed-materials.json";reviewed=np.zeros_like(labels);bad=np.zeros_like(paths)
    if manifest.exists():
        data=json.loads(manifest.read_text())
        if data.get("crs")!="EPSG:27700":raise ValueError("Reviewed material CRS differs")
        for f in data["features"]:
            p=f["properties"];code=BY_NAME.get(p.get("appearance"));row={"id":f.get("id"),"status":"withheld"};report["reviewed"].append(row)
            if not code or p.get("reviewed_registration") is not True or not p.get("source_url") or not p.get("observed_date") or p.get("source_kind") not in ("as_built","reviewed_ground_photo","reviewed_field_survey","reviewed_annotation"):continue
            try:datetime.date.fromisoformat(p["observed_date"]);g=shape(f["geometry"])
            except (ValueError,TypeError):continue
            if g.geom_type not in ("Polygon","MultiPolygon") or not g.is_valid or g.is_empty:continue
            z,x=cells(g,False);use=paths[z,x];z,x=z[use],x[use];bad[z,x]|=(reviewed[z,x]!=0)&(reviewed[z,x]!=code);reviewed[z,x]=code
            row.update(status="scoped_candidate",cells=int(len(x)),appearance=p["appearance"],source_url=p["source_url"])
        reviewed[bad]=0;labels[reviewed!=0]=reviewed[reviewed!=0];labels[bad]=0
        provenance[reviewed!=0]=2;provenance[bad]=0

    config_path=source/"config.json"
    settings=json.loads(config_path.read_text()) if config_path.exists() else {}
    if settings.get("extra_material_sources",False):
        from voxel_mapper.extra_material_sources import line_seeds
        seeds,line_conflict=line_seeds(source,evidence,path_areas,cells,paths,labels,bad|conflict)
        conflict|=line_conflict
        labels[seeds!=0]=seeds[seeds!=0];provenance[seeds!=0]=1
        report["mapped_line_seed_cells"]=int(np.count_nonzero(seeds))
        report["mapped_line_conflicts"]=int(line_conflict.sum())
    # Optional registered intensity raster: evidence coverage only; no model
    # checkpoint or radiometric calibration is assumed.
    intensity=root/"ground-intensity.tif";report["intensity"]={"status":"not_registered"}
    if intensity.exists():
        import rasterio
        with rasterio.open(intensity) as ds:
            if ds.crs is not None and ds.crs.to_epsg()==27700 and ds.shape==paths.shape:
                config=json.loads((source/"config.json").read_text());from rasterio.transform import from_bounds
                if ds.transform==from_bounds(*config["bounds_bng"],paths.shape[1],paths.shape[0]):
                    observed=~np.ma.getmaskarray(ds.read(1,masked=True));report["intensity"]={"status":"aligned_context_only","path_cells":int((paths&observed).sum()),"sha256":sha(intensity)}
    lidar_receipt=root/'intensity-receipt.json';survey=root/'ground-intensity-survey.tif'
    if lidar_receipt.exists():report['intensity']['acquisition']=json.loads(lidar_receipt.read_text())
    if intensity.exists() and lidar_receipt.exists() and survey.exists() and report['intensity']['status']=='aligned_context_only':
        from voxel_mapper.lidar_material import infer,SCHEMA
        r=json.loads(lidar_receipt.read_text())
        if r.get('schema')!=SCHEMA or r.get('status')!='available' or r.get('bounds')!=config['bounds_bng'] or r.get('sha256')!=sha(intensity) or r.get('survey_sha256')!=sha(survey):raise ValueError('LiDAR material evidence checksum or identity differs')
        with rasterio.open(intensity) as ds, rasterio.open(survey) as ss:
            if ss.crs!=ds.crs or ss.shape!=ds.shape or ss.transform!=ds.transform:raise ValueError('LiDAR material survey grid differs')
            values=ds.read(1,masked=True).astype(np.float32).filled(np.nan);ids=ss.read(1)
        if np.any(ids>len(r['tiles'])):raise ValueError('Unknown LiDAR survey index')
        from voxel_mapper.material_fusion import read_rgb,classify,polygon_grid
        rgb=read_rgb(root,config['bounds_bng'],paths.shape)
        report['fusion']={'status':'registered_rgb_missing','assigned_cells':0}
        if rgb is not None:
            polygons=polygon_grid(path_areas,cells,paths)
            fused,fusion_report=classify(rgb,values,ids,reviewed,paths,labels,bad|conflict,polygons)
            labels[fused!=0]=fused[fused!=0];provenance[fused!=0]=3
            report['fusion']={'status':'evaluated',**fusion_report}
        inferred,calibration=infer(values,ids,reviewed,paths,labels,bad|conflict)
        labels[inferred!=0]=inferred[inferred!=0];provenance[inferred!=0]=4
        report['intensity'].update(status='calibrated_inference' if inferred.any() else 'aligned_uncalibrated',assigned_cells=int(np.count_nonzero(inferred)),calibration=calibration)
    config_path=source/'config.json'
    settings=json.loads(config_path.read_text()) if config_path.exists() else {}
    if (root/'published-intensity-catalogue.json').exists():
        from voxel_mapper.lidar_survey_expansion import resolve_context
        report['expanded_lidar']=resolve_context(root,settings['bounds_bng'],paths)
    distance=np.full(paths.shape,255,np.uint8);distance[labels!=0]=0
    report['completion']={'status':'disabled','filled_cells':0}
    report['connected_completion']={'status':'disabled'}
    if settings.get('connected_materials',False):
        import rasterio
        from rasterio.transform import from_bounds
        from voxel_mapper.material_fusion import polygon_grid
        from voxel_mapper.connected_materials import polygon_constraints,propagate
        polygons=polygon_grid(path_areas,cells,paths)
        constraints,pairs,network=polygon_constraints(path_areas,ngd,polygons)
        with rasterio.open(source/'ea-dtm.tif') as ds:
            if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.shape!=paths.shape or ds.transform!=from_bounds(*settings['bounds_bng'],paths.shape[1],paths.shape[0]):raise ValueError('Connected material terrain grid mismatch')
            terrain=ds.read(1,masked=True).astype(np.float32).filled(np.nan)
        original=labels.copy()
        labels,distance,crossed,ties,completion=propagate(labels,polygons,paths,bad|conflict,constraints,terrain,pairs)
        provenance[(original==0)&(labels!=0)&~crossed]=5
        provenance[(original==0)&(labels!=0)&crossed]=6
        report['connected_completion']={'status':'evaluated',**network,**completion}
        # Compare the two algorithms on identical sources and original seeds.
        # Do not attribute differences between independent acquisitions to this phase.
        from voxel_mapper.material_completion import complete
        baseline,_,_,_=complete(original,polygons,paths,bad|conflict,max_distance=24)
        old=paths&(baseline!=0);new=paths&(labels!=0);total=int(paths.sum())
        report['connected_completion']['same_source_comparison']={
            'paving_cells':total,'baseline_assigned_cells':int(old.sum()),'connected_assigned_cells':int(new.sum()),
            'newly_assigned_cells':int((new&~old).sum()),'now_withheld_cells':int((old&~new).sum()),
            'changed_existing_inferences':int((old&new&(baseline!=labels)).sum()),
            'net_additional_cells':int(new.sum())-int(old.sum()),
            'baseline_coverage_pct':round(100*int(old.sum())/total,4) if total else 0,
            'connected_coverage_pct':round(100*int(new.sum())/total,4) if total else 0,
            'accuracy_verified':False}
        if layers is not None:layers['material_surface_constraint']=constraints
    elif settings.get('material_completion',False):
        from voxel_mapper.material_fusion import polygon_grid
        from voxel_mapper.material_completion import complete
        polygons=polygon_grid(path_areas,cells,paths)
        original=labels.copy()
        labels,distance,ties,completion=complete(labels,polygons,paths,bad|conflict,max_distance=24)
        provenance[(original==0)&(labels!=0)]=5
        report['completion']={'status':'evaluated',**completion}
    if settings.get('lidar_calibration',False):
        from voxel_mapper.material_fusion import polygon_grid
        from voxel_mapper.connected_materials import polygon_constraints
        from voxel_mapper.lidar_calibration import resolve as calibrate
        polygons=polygon_grid(path_areas,cells,paths)
        constraints,_,_=polygon_constraints(path_areas,ngd,polygons)
        candidates,calibration=calibrate(source,settings['bounds_bng'],paths,polygons,constraints,labels,provenance,bad|conflict)
        before=int((paths&(labels!=0)).sum());total=int(paths.sum())
        if np.any((candidates!=0)&((labels!=0)|~paths|bad|conflict)):raise ValueError('LiDAR candidate attempted to overwrite protected paving')
        labels[candidates!=0]=candidates[candidates!=0];provenance[candidates!=0]=7
        after=int((paths&(labels!=0)).sum())
        calibration['same_source_comparison']={'paving_cells':total,'baseline_assigned_cells':before,'assigned_cells_after_calibration':after,'net_additional_cells':after-before,'baseline_coverage_pct':round(100*before/total,4) if total else 0,'coverage_pct':round(100*after/total,4) if total else 0,'new_cells_by_material':{LABELS[int(k)]:int(n) for k,n in zip(*np.unique(candidates[candidates!=0],return_counts=True))},'independent_accuracy_verified':False}
        report['lidar_calibration']=calibration
    if settings.get('explicit_material_areas',False):
        from voxel_mapper.material_fusion import polygon_grid
        from voxel_mapper.explicit_material_areas import apply as apply_explicit
        report['explicit_area_corrections']=apply_explicit(path_areas,cells,paths,polygon_grid(path_areas,cells,paths),settings,labels,provenance,distance,bad|conflict)
    if settings.get('bounds_bng') and settings.get('material_completion',False):
        from voxel_mapper.lidar_surface_features import read_features,unresolved_audit
        from voxel_mapper.material_fusion import polygon_grid
        from voxel_mapper.connected_materials import polygon_constraints
        polygons=polygon_grid(path_areas,cells,paths)
        constraints,_,_=polygon_constraints(path_areas,ngd,polygons)
        features=read_features(root,settings['bounds_bng'],paths.shape)
        density,roughness,_=features if features is not None else (None,None,None)
        gap,report['unresolved_material_audit']=unresolved_audit(labels,paths,polygons,constraints,bad|conflict,density,roughness)
        if layers is not None:layers['material_gap_priority']=gap
    report['provenance_counts']={name:int((paths&(provenance==code)).sum()) for code,name in enumerate(('unresolved','mapped_tag','reviewed','combined_model','intensity_model','polygon_fill','connected_fill','lidar_calibration_candidate','user_area_correction'))}
    if layers is not None:layers.update(material_provenance=provenance,material_support_distance=distance)
    report.update(assigned_cells=int(np.count_nonzero(labels)),unresolved_cells=int((paths&(labels==0)).sum()),conflict_cells=int((bad|conflict).sum()),assigned_by_material={LABELS[int(k)]:int(n) for k,n in zip(*np.unique(labels[labels!=0],return_counts=True))},independent_material_accuracy_verified=False)
    return labels,report
