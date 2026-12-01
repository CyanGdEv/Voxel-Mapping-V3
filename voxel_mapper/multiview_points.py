"""Calibrated multi-view point triangulation, no synthesized mesh or hidden surfaces."""
from collections import Counter
from datetime import date
import math
import numpy as np

def camera(spec):
    k=np.asarray(spec["intrinsics"],float);r=np.asarray(spec["world_to_camera_rotation"],float);c=np.asarray(spec["centre_bng_odn"],float)
    if k.shape!=(3,3) or r.shape!=(3,3) or c.shape!=(3,) or not all(np.isfinite(x).all() for x in (k,r,c)):
        raise ValueError("Finite calibrated camera required")
    if not np.allclose(k[2],[0,0,1],atol=1e-10) or k[0,0]<=0 or k[1,1]<=0 or not np.allclose(r@r.T,np.eye(3),atol=1e-7) or abs(np.linalg.det(r)-1)>1e-7:
        raise ValueError("Invalid intrinsics or proper rotation")
    width,height=spec["image_size"]
    if type(width) is not int or type(height) is not int or not 1<=width<=16000 or not 1<=height<=16000:
        raise ValueError("Invalid image size")
    if spec.get("undistorted") is not True or spec.get("crs")!="EPSG:27700" or spec.get("vertical_datum")!="ODN":
        raise ValueError("Explicit undistorted BNG/ODN camera required")
    date.fromisoformat(spec["capture_date"])
    if not spec.get("capture_group") or not spec.get("image_sha256"):raise ValueError("Capture identity required")
    return k,r,c

def project(point,cam):
    k,r,c=cam
    local=r@(point-c)
    if local[2]<=1e-6:return None
    q=k@local
    return q[:2]/q[2]

def validate_camera(spec,controls):
    cam=camera(spec)
    if not 6<=len(controls)<=1000:raise ValueError("Six independent camera check points required")
    xyz=np.asarray([a["xyz_bng_odn"] for a in controls],float);pixels=np.asarray([a["pixel"] for a in controls],float)
    if xyz.shape!=(len(controls),3) or pixels.shape!=(len(controls),2) or not np.isfinite(xyz).all() or not np.isfinite(pixels).all():
        raise ValueError("Invalid camera checkpoints")
    if len(np.unique(xyz,axis=0))!=len(xyz) or len(np.unique(pixels,axis=0))!=len(pixels) or np.linalg.matrix_rank(xyz-xyz.mean(0),tol=1e-6)<3:
        raise ValueError("Distinct noncoplanar camera checkpoints required")
    size=np.asarray(spec["image_size"])
    if np.any(pixels<0) or np.any(pixels>=size) or np.any(np.ptp(pixels,axis=0)<.25*size):raise ValueError("Insufficient image checkpoint spread")
    projected=[project(p,cam) for p in xyz]
    if any(p is None for p in projected):raise ValueError("Checkpoint behind camera")
    err=np.linalg.norm(np.asarray(projected)-pixels,axis=1)
    if err.max()>2 or np.sqrt(np.mean(err**2))>1:raise ValueError("Camera reprojection checkpoints failed")
    return cam,{"checkpoint_count":len(err),"rmse_px":float(np.sqrt(np.mean(err**2))),"max_error_px":float(err.max())}

def triangulate(specs,tracks,*,max_tracks=100000,max_reprojection_px=2.,min_angle_deg=5.,max_ray_residual_m=.15,max_range_m=150.):
    """Triangulate explicitly matched image pixels. Third view is never fitted."""
    if not 3<=len(specs)<=100 or len(tracks)>max_tracks:raise ValueError("Bounded multi-view input required")
    if not 0<max_reprojection_px<=2 or not 5<=min_angle_deg<=90 or not 0<max_ray_residual_m<=.15 or not 0<max_range_m<=150:raise ValueError("Invalid geometric gates")
    cams={};metrics={};hashes=set()
    for s in specs:
        ident=s["id"]
        if ident in cams or s["image_sha256"] in hashes:raise ValueError("Duplicate camera or image")
        hashes.add(s["image_sha256"])
        cam,metrics[ident]=validate_camera(s,s["checkpoints"]);cams[ident]=(s,cam)
    rows=[];seen=set()
    for track in tracks:
        ident=track["id"]
        if ident in seen:raise ValueError("Duplicate observation track")
        seen.add(ident)
        obs=track["observations"];used=set();fit=[];check=[]
        for o in obs:
            cid=o["camera_id"]
            if cid not in cams or cid in used or o.get("role") not in ("fit","check"):raise ValueError("Invalid camera observation identity")
            used.add(cid);s,cam=cams[cid];uv=np.asarray(o["pixel"],float)
            if uv.shape!=(2,) or not np.isfinite(uv).all() or np.any(uv<0) or np.any(uv>=s["image_size"]):raise ValueError("Pixel outside calibrated image")
            k,r,c=cam;ray=r.T@np.linalg.solve(k,np.r_[uv,1.]);ray/=np.linalg.norm(ray)
            (fit if o["role"]=="fit" else check).append((s,cam,uv,ray))
        row={"id":ident,"observations":obs,"status":"withheld"}
        if len(fit)<2 or not check:
            row["reason"]="insufficient_views";rows.append(row);continue
        groups={s["capture_group"] for s,_,_,_ in fit}
        if len(groups)<2 or any(s["capture_group"] in groups for s,_,_,_ in check):
            row["reason"]="check_capture_not_independent";rows.append(row);continue
        # Do not combine photographs from different days into an as-built point.
        if len({s["capture_date"] for s,_,_,_ in fit+check})!=1:
            row["reason"]="capture_date_mismatch";rows.append(row);continue
        angles=[math.degrees(math.acos(float(np.clip(abs(a[3]@b[3]),0,1)))) for i,a in enumerate(fit) for b in fit[i+1:]]
        angle=max(angles)
        if angle<min_angle_deg:
            row["reason"]="weak_parallax";rows.append(row);continue
        # Work relative to one camera to preserve precision at full BNG coordinates.
        origin=fit[0][1][2];m=np.zeros((3,3));rhs=np.zeros(3)
        for _,(_,_,c),_,ray in fit:
            a=np.eye(3)-np.outer(ray,ray);m+=a;rhs+=a@(c-origin)
        if np.linalg.cond(m)>1e5:
            row["reason"]="ill_conditioned_rays";rows.append(row);continue
        point=origin+np.linalg.solve(m,rhs)
        err=[];res=[];ranges=[];valid=True
        for _,cam,uv,ray in fit+check:
            delta=point-cam[2];pred=project(point,cam)
            if pred is None:valid=False;break
            err.append(float(np.linalg.norm(pred-uv)));res.append(float(np.linalg.norm(delta-(delta@ray)*ray)));ranges.append(float(np.linalg.norm(delta)))
        if not valid or max(ranges)>max_range_m or max(err)>max_reprojection_px or max(res)>max_ray_residual_m:
            row["reason"]="reprojection_or_metric_ray_check_failed";rows.append(row);continue
        row.update(status="triangulated_review_candidate",xyz_bng_odn=point.tolist(),fit_views=len(fit),check_views=len(check),
                   max_parallax_deg=angle,max_reprojection_px=max(err),max_ray_residual_m=max(res),placement_eligible=False)
        rows.append(row)
    return {"camera_checks":metrics,"tracks":rows,"counts":dict(Counter(r["status"] for r in rows)),
            "withheld_reasons":dict(Counter(r["reason"] for r in rows if r["status"]=="withheld")),
            "generated_mesh_faces":0,"native_blocks_changed":0,"accepted_production_voxels":0,
            "limitations":["Triangulated points are derived measurements, not original LiDAR returns.",
                           "Camera calibration and image correspondences require independent real-world verification.",
                           "No dense reconstruction, surface completion, inferred depth or native placement."]}
