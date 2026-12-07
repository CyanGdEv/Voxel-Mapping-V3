"""Measured bathymetry: source discovery and datum-safe, bounded native bed intake."""
import json,datetime
from pathlib import Path
import numpy as np
import requests
from voxel_mapper.public_evidence import sha
EMPTY=-32768
INDEX="https://environment.data.gov.uk/KB6uNVj5ZcJr7jUP/ArcGIS/rest/services/Bathymetry_Catalogues/FeatureServer/0/query"
SOURCES={
 "ea_multibeam":{"url":"https://www.data.gov.uk/dataset/52b3a813-69c6-4b6f-8684-fd0bdc4aa71b/multibeam-bathymetry","role":"surveyed_bed","native_resolution_m":.5,"vertical_datum":"ODN","licence":"OGL"},
 "ukho":{"url":"https://www.gov.uk/guidance/inspire-portal-and-medin-bathymetry-data-archive-centre","role":"marine_survey_candidate","datum":"survey-dependent"},
 "ea_surfzone":{"url":"https://www.data.gov.uk/dataset/fe455db0-5ce5-4d63-8b38-d74612eb43d5/surfzone-digital-elevation-model-dem-2m","role":"coastal_context","native_resolution_m":2},
 "thorpe_ucl_2016":{"url":"https://discovery.ucl.ac.uk/id/eprint/10115225/1/ecrc_report_176_Goodrich%20%26%20Goldsmith_2016_RiverThamesLakes.pdf","role":"dated_lake_survey_candidate"},
 "thorpe_rts_2021_22":{"url":"https://www.riverthamesscheme.org.uk/__data/assets/pdf_file/0007/362284/Appendix-7.5-Macrophyte-and-Macroinvertebrate-2021-and-2022-Survey-Report.pdf","role":"dated_lake_survey_candidate"},
 "ukceh":{"url":"https://uklakes.ceh.ac.uk/","role":"lake_identity_and_depth_statistics_only"},
 "engineering_as_built":{"role":"reviewed_engineering_survey","datum":"must be verified"},
 "drained_dtm":{"role":"reviewed_exposed_bed_survey","datum":"must be verified"}
}
PARKS={"alton-towers":[406912,342896,408992,344016],"chessington":[516480,161664,518144,163200],"thorpe-park":[503040,167680,504064,168960]}

def discover(bounds,get=None):
    """Official coverage query; no coverage is different from query failure."""
    get=get or requests.get
    report={"bounds_bng":list(bounds),"source":SOURCES["ea_multibeam"],"status":"unavailable","tiles":[]}
    params={"where":"1=1","geometry":",".join(map(str,bounds)),"geometryType":"esriGeometryEnvelope","inSR":27700,"spatialRel":"esriSpatialRelIntersects","outFields":"objectid,filename,polygon_id,project_id,sd_srvy,ed_srvy,year,resolution,os_ref,os_ref_5k,srvy_type,coverage","returnGeometry":"false","f":"json","resultRecordCount":2000}
    try:
        r=get(INDEX,params=params,timeout=(10,35));r.raise_for_status()
        if len(r.content)>4_000_000:raise ValueError("oversized_response")
        data=r.json()
        if "error" in data or data.get("exceededTransferLimit") or not isinstance(data.get("features"),list):raise ValueError("incomplete_query")
        rows=[f["attributes"] for f in data["features"]]
        if len({r["objectid"] for r in rows})!=len(rows):raise ValueError("duplicate_ids")
        report.update(status="coverage_candidates" if rows else "no_index_intersection",tiles=rows)
    except Exception as exc:report["reason"]=type(exc).__name__
    return report

def read_crop(path,transform,shape):
    """Accept aligned native 0.25/0.5/1m ODN rasters; aggregate full valid cells only.

    A reviewed manifest asserts vertical datum. CRS and native grid are checked
    independently. No upsampling or extrapolation. Partial source cells stay unknown.
    """
    import rasterio
    from rasterio.windows import Window
    from affine import Affine
    with rasterio.open(path) as ds:
        if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.count!=1:raise ValueError("BNG single band required")
        res=ds.res[0]
        if res not in (.25,.5,1.) or ds.res[1]!=res or ds.transform.b!=0 or ds.transform.d!=0 or ds.transform.e!=-res:raise ValueError("native aligned sub-metre or metre raster required")
        if transform.a!=1 or transform.e!=-1 or transform.b or transform.d:raise ValueError("exact 1m target required")
        k=int(1/res);col,row=(~ds.transform)*(transform.c,transform.f)
        if abs(col-round(col))>1e-5 or abs(row-round(row))>1e-5:raise ValueError("survey registration mismatch")
        h,w=shape
        if h*w*k*k>64_000_000:raise ValueError("survey raster budget exceeded")
        a=ds.read(1,window=Window(round(col),round(row),w*k,h*k),boundless=True,masked=True).astype(np.float32).filled(np.nan)
        a=a.reshape(h,k,w,k)
        full=np.isfinite(a).all(axis=(1,3));out=np.mean(a,axis=(1,3));out[~full]=np.nan
        return out,res

def load_beds(source,transform,ground,wet,offset,protected):
    """Only dated surveyed bed elevations paired with measured ODN water levels.

    No average/max-depth values can enter this path. Where the independently
    measured water surface does not match the existing quantized water surface,
    withhold rather than raise water or alter neighbouring terrain.
    """
    manifest=source/"bathymetry"/"manifest.json"
    bed=np.full(ground.shape,EMPTY,np.int16)
    report={"status":"no_registered_survey","accepted_cells":0,"sources":[],"unknown_water_cells":int(wet.sum()),"catalogue":None}
    scan=source/"bathymetry"/"catalogue.json"
    if scan.exists():report["catalogue"]=json.loads(scan.read_text())
    if not manifest.exists():return bed,report
    entries=json.loads(manifest.read_text())["surveys"]
    candidate=[]
    for e in entries:
        row={"id":e.get("id"),"status":"withheld"};report["sources"].append(row)
        try:
            if e.get("kind") not in ("multibeam","singlebeam_gridded","as_built_bed_survey","drained_bed_survey","bathymetric_lidar") or e.get("vertical_datum")!="ODN" or e.get("units")!="m" or e.get("reviewed_registration") is not True:raise ValueError("survey_metadata_required")
            if not e.get("source_url") or not e.get("licence") or not e.get("water_level_source"):raise ValueError("source_provenance_required")
            date=datetime.date.fromisoformat(e["survey_date"]);water_date=datetime.date.fromisoformat(e["water_level_date"])
            if date!=water_date:raise ValueError("water_level_survey_date_mismatch")
            path=(manifest.parent/e["bed_raster"]).resolve()
            if not path.is_relative_to(manifest.parent.resolve()) or sha(path)!=e["sha256"]:raise ValueError("source_hash_or_path_mismatch")
            level=float(e["water_surface_odn_m"])
            if not np.isfinite(level):raise ValueError("water_level_required")
            raw,res=read_crop(path,transform,ground.shape)
            surface_y=int(np.rint(level)-offset-1)
            proposed=np.where(np.isfinite(raw),np.rint(raw)-offset-1,EMPTY)
            use=np.isfinite(raw)&wet&~protected&(ground==surface_y)&(proposed>=-64)&(proposed<ground)&(raw<level)
            uncertainty=e.get("vertical_accuracy_m")
            uncertainty=float(uncertainty) if uncertainty is not None else float("inf")
            if uncertainty<0 or np.isnan(uncertainty):raise ValueError("invalid_accuracy")
            candidate.append(((uncertainty,res,-date.toordinal()),proposed.astype(np.int16),use,row))
            row.update(status="eligible",native_resolution_m=res,source_url=e["source_url"],survey_date=e["survey_date"],water_surface_odn_m=level,eligible_cells=int(use.sum()),sha256=e["sha256"])
        except Exception as exc:row["reason"]=type(exc).__name__
    # Prefer known vertical accuracy, then native resolution and date. Never
    # average contradictory independent bed surveys; withhold conflict cells.
    conflict=np.zeros_like(wet);occupied=np.zeros_like(wet)
    for rank,values,use,row in sorted(candidate,key=lambda c:c[0]):
        conflict|=occupied&use&(np.abs(bed.astype(np.int32)-values)>1)
        new=use&~occupied;bed[new]=values[new];occupied|=use
        row["selected_before_conflict_cells"]=int(new.sum())
    bed[conflict]=EMPTY
    accepted=bed!=EMPTY
    report.update(status="surveyed_bed_applied" if accepted.any() else "no_eligible_bed_cells",accepted_cells=int(accepted.sum()),conflicting_cells=int(conflict.sum()),unknown_water_cells=int((wet&~accepted).sum()))
    if accepted.any():
        depth=ground[accepted].astype(np.int32)-bed[accepted]
        report["depth_blocks_range"]=[int(depth.min()),int(depth.max())]
    return bed,report
