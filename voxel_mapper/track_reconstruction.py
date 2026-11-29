"""Experimental local track learning from reviewed 3-D return voxels.

A local curve is context, not survey truth. Supports/queue are reviewed negatives
for *track*, not foliage negatives. Never use scores as calibrated park-wide
confidence, or bridge unbracketed gaps. No production-world writes occur here.
"""
from __future__ import annotations

import numpy as np


def fit_curve(xyz):
    """Fit a single-valued local bend; reject short/degenerate annotations."""
    p = np.asarray(xyz, float)
    if p.ndim != 2 or p.shape[1] != 3 or len(p) < 8 or not np.isfinite(p).all():
        raise ValueError('At least eight finite reviewed track returns required')
    centre = p[:, [0, 2]].mean(axis=0)
    _, s, vh = np.linalg.svd(p[:, [0, 2]] - centre, full_matrices=False)
    axis = vh[0]
    if axis[np.argmax(np.abs(axis))] < 0:
        axis = -axis
    normal = np.array([-axis[1], axis[0]])
    u = (p[:, [0, 2]] - centre) @ axis
    if np.ptp(u) < 6 or s[0] < 2 * s[1]:
        raise ValueError('Track needs a local, non-reversing longitudinal axis')
    # Equal-weight metre bins avoid dense patches controlling the local bend.
    bins = np.floor(u).astype(int)
    points = np.array([np.median(p[bins == b], axis=0) for b in np.unique(bins)])
    uu = (points[:, [0, 2]] - centre) @ axis
    scale = max(np.ptp(uu) / 2, 1.)
    coefficients = np.polynomial.polynomial.polyfit(
        uu / scale, np.column_stack([(points[:, [0, 2]] - centre) @ normal, points[:, 1]]),
        min(3, len(points) - 1))
    return dict(centre=centre.tolist(), axis=axis.tolist(), normal=normal.tolist(),
                scale=float(scale), coefficients=coefficients.tolist(),
                u_min=float(u.min()), u_max=float(u.max()))


def curve_context(xyz, curve):
    p = np.asarray(xyz, float)
    q = p[:, [0, 2]] - curve['centre']
    u = q @ curve['axis']
    predicted = np.polynomial.polynomial.polyval(u / curve['scale'], np.array(curve['coefficients'])).T
    residual = np.column_stack([q @ curve['normal'] - predicted[:, 0], p[:, 1] - predicted[:, 1]])
    outside = np.maximum(np.maximum(curve['u_min'] - u, u - curve['u_max']), 0)
    return u, np.column_stack([np.abs(residual), np.linalg.norm(residual, axis=1), outside])


def shape_features(xyz, hag, return_counts):
    """Multiscale measured neighbourhood shape, without semantic pseudo-labels."""
    from scipy.spatial import cKDTree
    p = np.asarray(xyz, float)
    if not np.isfinite(p).all():
        raise ValueError('Finite measured centroids required')
    distance, indices = cKDTree(p).query(p, k=min(32, len(p)), distance_upper_bound=5.)
    result = [np.asarray(hag, float), np.log1p(return_counts)]
    names = ['height_above_dtm_m', 'log_return_count']
    for radius in (1.75, 3., 5.):
        output = np.full((len(p), 7), np.nan)
        for start in range(0, len(p), 8192):
            sl = slice(start, start + 8192)
            valid = np.isfinite(distance[sl]) & (distance[sl] <= radius)
            count = valid.sum(axis=1)
            neighbours = p[np.minimum(indices[sl], len(p) - 1)]
            mean = (neighbours * valid[..., None]).sum(axis=1) / np.maximum(count[:, None], 1)
            centred = (neighbours - mean[:, None, :]) * valid[..., None]
            covariance = np.einsum('nki,nkj->nij', centred, centred) / np.maximum(count[:, None, None], 1)
            values, vectors = np.linalg.eigh(covariance)
            l0, l1, l2 = values.T
            denominator = np.maximum(l2, 1e-9)
            features = np.column_stack([(l2-l1)/denominator, (l1-l0)/denominator,
                l0/denominator, np.sqrt(np.maximum(l0, 0)), np.abs(vectors[:, 1, 2]),
                np.abs(vectors[:, 1, 0]), count])
            features[count < 4, :6] = np.nan
            output[sl] = features
        result.extend(output.T)
        names.extend(f'{name}_{radius:g}m' for name in
                     ['linearity','planarity','scattering','roughness','axis_vertical','normal_vertical','count'])
    return np.column_stack(result).astype(np.float32), names


def buffered_folds(xyz, labels, *, buffer_m=3.):
    """Three longitudinal holdouts; buffer horizontal train/test coordinates.

    All folds remain on one selected object. This is an exploratory diagnostic,
    not independent geographic/generalisation validation.
    """
    from scipy.spatial import cKDTree
    p = np.asarray(xyz, float)
    axis = fit_curve(p[np.asarray(labels) == 2])['axis']
    u = p[:, [0, 2]] @ axis
    bounds = np.quantile(u[np.asarray(labels) == 2], [1/3, 2/3])
    assignments = np.searchsorted(bounds, u, side='right')
    for fold in range(3):
        test = np.flatnonzero(assignments == fold)
        distance = cKDTree(p[test][:, [0, 2]]).query(p[:, [0, 2]], k=1)[0]
        train = np.flatnonzero((assignments != fold) & (distance > buffer_m))
        if len(set((np.asarray(labels)[train] == 2).tolist())) != 2:
            raise ValueError('Buffered fold lacks reviewed track and non-track')
        yield train, test


def train_local(xyz, labels, features, *, seeds=(41, 42, 43), buffer_m=3.):
    """Train-only imputation; fit curve on training track in each holdout."""
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix, average_precision_score
    labels = np.asarray(labels)
    if not set(np.unique(labels)) <= {1, 2, 5}:
        raise ValueError('Only reviewed track/support/queue classes may train this model')
    y = labels == 2
    if not y.any() or y.all():
        raise ValueError('Reviewed track positives and non-track negatives required')
    def estimator(seed):
        return make_pipeline(SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True),
            ExtraTreesClassifier(n_estimators=128, max_depth=7, min_samples_leaf=2,
                                 class_weight='balanced', random_state=seed, n_jobs=1))
    oof = {role: np.full((len(seeds), len(y)), np.nan) for role in ['shape_only','shape_curve']}
    folds = []
    for train, test in buffered_folds(xyz, labels, buffer_m=buffer_m):
        curve = fit_curve(xyz[train][y[train]])
        context = curve_context(xyz, curve)[1]
        folds.append({'train_count':len(train), 'test_count':len(test),
                      'train_track':int(y[train].sum()), 'test_track':int(y[test].sum()),
                      'curve_training_indices':train[y[train]].tolist(),
                      'train_indices':train.tolist(),'test_indices':test.tolist()})
        for role in oof:
            x = features if role == 'shape_only' else np.column_stack([features, context])
            for i, seed in enumerate(seeds):
                model = estimator(seed).fit(x[train], y[train])
                oof[role][i, test] = model.predict_proba(x[test])[:, 1]
    if any(not np.isfinite(scores).all() for scores in oof.values()):
        raise ValueError('Every reviewed sample must receive held-out predictions')
    # Conservative operating point fixed before inference. Do not optimize on the
    # same small holdout and then present that score as an independent benchmark.
    threshold = .8
    diagnostics = {}
    for role, scores in oof.items():
        runs = []
        for seed, p in zip(seeds, scores):
            predicted = p >= threshold
            runs.append({'seed':seed,'precision':float(precision_score(y,predicted,zero_division=0)),
                'recall':float(recall_score(y,predicted,zero_division=0)),
                'f1':float(f1_score(y,predicted,zero_division=0)),
                'average_precision':float(average_precision_score(y,p)),
                'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,predicted,labels=[False,True]).ravel().tolist()})
        diagnostics[role] = runs
    curve = fit_curve(xyz[y])
    x = np.column_stack([features, curve_context(xyz, curve)[1]])
    models = [estimator(seed).fit(x, y) for seed in seeds]
    return dict(models=models,curve=curve,threshold=threshold,seeds=seeds), dict(
        diagnostics=diagnostics,folds=folds,buffer_m=buffer_m,threshold=threshold,
        scope='One user-selected object; supports and queue negatives only; no reviewed foliage negatives or independent area. No production promotion.')


def infer_local(model, xyz, features, reviewed_xyz, *, extension_m=6., tube_radius_m=1.5, reach_m=8.):
    """Require ensemble agreement, bounded curve and reach from original seeds."""
    from scipy.spatial import cKDTree
    if not 0 <= extension_m <= 8 or not 0 < tube_radius_m <= 2 or not 0 < reach_m <= 10:
        raise ValueError('Local inference bounds exceeded')
    u, context = curve_context(xyz, model['curve'])
    scores = np.array([m.predict_proba(np.column_stack([features, context]))[:, 1] for m in model['models']])
    minimum = scores.min(axis=0)
    # One-hop original seeds, never iterative self-confirming extension.
    distance = cKDTree(reviewed_xyz).query(xyz, k=1)[0]
    take = (minimum >= model['threshold']) & (context[:, 2] <= tube_radius_m) & (context[:, 3] <= extension_m) & (distance <= reach_m)
    return take, scores.mean(axis=0), minimum, context


def bridge_short_gaps(track, occupied, protected=(), *, max_gap_m=2.5, max_new_voxels=128):
    """Join short brackets only; every endpoint is an original observed voxel.

    These are inferred line segments, never measured points or training labels.
    Occupied scene voxels and explicit exclusions cannot be replaced. No newly
    added voxel can be an endpoint for further gap filling.
    """
    from scipy.spatial import cKDTree
    p = np.unique(np.asarray(track, dtype=np.int32), axis=0)
    if p.ndim != 2 or p.shape[1] != 3 or not 0 < max_gap_m <= 3 or not 0 <= max_new_voxels <= 512:
        raise ValueError('Bounded 3-D gap filling required')
    occupied = {tuple(v) for v in occupied}
    protected = {tuple(v) for v in protected}
    candidates = cKDTree(p).query_pairs(max_gap_m, output_type='ndarray')
    if len(candidates):
        candidates = candidates[np.argsort(np.linalg.norm(p[candidates[:, 0]]-p[candidates[:, 1]],axis=1),kind='stable')]
    added = {}; links = []; track_set = {tuple(v) for v in p}
    for i,j in candidates:
        a,b = p[i],p[j]
        # DDA between voxel centres; never dilate a sparse skeleton into walls.
        n = int(np.ceil(np.linalg.norm(b-a)*8)) + 1
        path = np.unique(np.floor(a + .5 + np.linspace(0,1,n)[:,None]*(b-a)).astype(np.int32),axis=0)
        missing = [tuple(v) for v in path if tuple(v) not in occupied]
        # A bracket crossing another measured structure is ineligible.
        if not missing or any(tuple(v) in protected or (tuple(v) in occupied and tuple(v) not in track_set) for v in path):
            continue
        new = [v for v in missing if v not in added]
        if len(added)+len(new) > max_new_voxels:
            continue
        for v in new:added[v]=(a.tolist(),b.tolist())
        if new:links.append({'start':a.tolist(),'end':b.tolist(),'length_m':float(np.linalg.norm(b-a)),'new_voxels':[[int(n) for n in v] for v in new]})
    return np.array(list(added),dtype=np.int32).reshape(-1,3), links


def component_count(voxels):
    """26-neighbour components of a voxel track display."""
    remaining = {tuple(p) for p in voxels}; count=0
    offsets = [(x,y,z) for x in (-1,0,1) for y in (-1,0,1) for z in (-1,0,1) if x or y or z]
    while remaining:
        count+=1;todo=[remaining.pop()]
        while todo:
            p=todo.pop()
            for d in offsets:
                q=tuple(p[i]+d[i] for i in range(3))
                if q in remaining:remaining.remove(q);todo.append(q)
    return count
