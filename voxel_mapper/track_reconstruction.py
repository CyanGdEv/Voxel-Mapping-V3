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


def mapped_track_circuit(elements, seed_xz, grid, crs):
    """Select a complete mapped circuit by reviewed seeds, never by park name.

    Returns a 2-D search route only. Missing/branched topology cannot become a
    fabricated circuit or height profile. Shared OSM node IDs establish joins.
    """
    from affine import Affine
    from pyproj import Transformer
    from shapely.geometry import LineString, Point
    from collections import defaultdict
    inverse = ~Affine(*grid)
    project = Transformer.from_crs(4326, crs, always_xy=True)
    seeds = np.asarray(seed_xz, float)
    if seeds.ndim != 2 or seeds.shape[1] != 2 or not len(seeds) or not np.isfinite(seeds).all():
        raise ValueError('Finite reviewed horizontal seeds required')
    ways = []
    for element in elements:
        if element.get('type') != 'way' or element.get('tags', {}).get('roller_coaster') != 'track':
            continue
        nodes, geom = element.get('nodes', []), element.get('geometry', [])
        if len(nodes) < 2 or len(nodes) != len(geom):
            raise ValueError('Incomplete mapped track way')
        xy = np.array([inverse * project.transform(p['lon'], p['lat']) for p in geom])
        if not np.isfinite(xy).all() or np.any(np.linalg.norm(np.diff(xy, axis=0), axis=1) <= 0):
            raise ValueError('Invalid mapped track segments')
        ways.append((element, xy, LineString(xy)))
    if not ways or len(ways) > 2048:
        raise ValueError('Bounded mapped track evidence required')
    adjacent = defaultdict(set)
    # Include every node so a branch at an internal node is detectable.
    for i, (element, _, _) in enumerate(ways):
        for node in element['nodes']:
            adjacent[node].add(i)
    remaining = set(range(len(ways))); components = []
    while remaining:
        component = {remaining.pop()}; todo = list(component)
        while todo:
            i = todo.pop()
            for node in ways[i][0]['nodes']:
                for j in list(adjacent[node] & remaining):
                    remaining.remove(j); component.add(j); todo.append(j)
        components.append(component)
    distances = [float(np.median([min(ways[i][2].distance(Point(p)) for i in component)
                                  for p in seeds])) for component in components]
    ranking = np.argsort(distances)
    if distances[ranking[0]] > 4 or (len(ranking) > 1 and distances[ranking[1]] - distances[ranking[0]] < 4):
        raise ValueError('Reviewed seeds do not identify one nearby mapped circuit')
    selected = components[int(ranking[0])]
    edge_degree = defaultdict(int); positions = {}
    for i in selected:
        element, xy, _ = ways[i]
        for a, b in zip(element['nodes'][:-1], element['nodes'][1:]):
            edge_degree[a] += 1; edge_degree[b] += 1
        for node, position in zip(element['nodes'], xy):
            if node in positions and not np.array_equal(positions[node], position):
                raise ValueError('Shared-node coordinates conflict')
            positions[node] = position
    if any(degree != 2 for degree in edge_degree.values()):
        raise ValueError('Mapped route is open or branched; complete circuit withheld')
    first = min(selected, key=lambda i: ways[i][0]['id'])
    start = ways[first][0]['nodes'][0]; current = start; unused = set(selected)
    path = []; ordered = []; covered_segments = []
    while unused:
        possible = [i for i in unused if current in (ways[i][0]['nodes'][0], ways[i][0]['nodes'][-1])]
        if not possible:
            raise ValueError('Mapped ways cannot be ordered without inventing a join')
        i = min(possible, key=lambda j: ways[j][0]['id']); element, xy, _ = ways[i]
        reverse = element['nodes'][0] != current
        part = xy[::-1] if reverse else xy
        path.extend(part.tolist() if not path else part[1:].tolist())
        current = element['nodes'][0] if reverse else element['nodes'][-1]
        tags=element.get('tags', {})
        covered_segments.extend([tags.get('covered')not in(None,'no')or tags.get('tunnel')not in(None,'no')]*(len(part)-1))
        unused.remove(i); ordered.append({'source_way_id': element['id'], 'reversed': reverse,
                                          'tags': element.get('tags', {})})
    if current != start or not np.array_equal(path[0], path[-1]):
        raise ValueError('Mapped circuit does not close')
    path = np.array(path, float)
    return {'path_xz': path, 'ways': ordered, 'closed': True,
            'horizontal_length_m': float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum()),
            'covered_segments':covered_segments,'mapped_covered_horizontal_length_m':float(np.linalg.norm(np.diff(path,axis=0),axis=1)[covered_segments].sum()),
            'reviewed_seed_median_distance_m': distances[int(ranking[0])],
            'other_component_minimum_distance_m': min((d for i, d in enumerate(distances)
                                                       if i != int(ranking[0])), default=None)}


def project_track_points(xz, path):
    """Horizontal route distance/chainage; never manufactures elevation."""
    q = np.asarray(xz, float); path = np.asarray(path, float)
    if q.ndim != 2 or q.shape[1] != 2 or not np.isfinite(q).all() or path.ndim != 2 or path.shape[1] != 2 or not np.isfinite(path).all():
        raise ValueError('Finite paired route/query coordinates required')
    delta = np.diff(path, axis=0); lengths = np.linalg.norm(delta, axis=1)
    if len(lengths) == 0 or np.any(lengths <= 0):
        raise ValueError('Nonzero route segments required')
    distance = np.full(len(q), np.inf); chainage = np.zeros(len(q)); segment = np.zeros(len(q), int)
    offset = 0.
    for i, (a, v, length) in enumerate(zip(path[:-1], delta, lengths)):
        t = np.clip(((q-a) @ v)/(length*length), 0, 1)
        d = np.linalg.norm(q-(a+t[:,None]*v), axis=1)
        take = d < distance
        distance[take] = d[take]; chainage[take] = offset + t[take]*length; segment[take] = i
        offset += length
    return distance, chainage, segment


def train_circuit_shapes(xyz, labels, features, *, seeds=(41,42,43), buffer_m=3., threshold=.8):
    """Reviewed-only track versus non-track; no single-valued curve assumption.

    Buffered folds remain a selected object diagnostic. Unmarked foliage is not
    a negative, and full-circuit predictions remain unaccepted review candidates.
    """
    from scipy.spatial import cKDTree
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score, average_precision_score
    p, labels, features = np.asarray(xyz, float), np.asarray(labels), np.asarray(features)
    if (p.shape != (len(labels),3) or features.ndim != 2 or len(features) != len(labels)
            or not np.isfinite(p).all() or not set(np.unique(labels)) <= {1,2,3,4,5}
            or not 0 < buffer_m <= 10 or not .5 <= threshold < 1):
        raise ValueError('Reviewed paired structural training required')
    y = labels == 2
    if y.sum() < 12 or (~y).sum() < 12:
        raise ValueError('Reviewed track and non-track examples required')
    _, _, axes = np.linalg.svd(p[y][:,[0,2]]-p[y][:,[0,2]].mean(0), full_matrices=False)
    u = p[:,[0,2]] @ axes[0]
    assignment = np.searchsorted(np.quantile(u[y],[1/3,2/3]),u,side='right')
    scores = np.full((len(seeds),len(y)),np.nan); folds=[]
    def estimator(seed):
        return make_pipeline(SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True),
            ExtraTreesClassifier(n_estimators=128,max_depth=7,min_samples_leaf=2,
                                 class_weight='balanced',random_state=seed,n_jobs=1))
    for fold in range(3):
        test=np.flatnonzero(assignment==fold)
        distance=cKDTree(p[test][:,[0,2]]).query(p[:,[0,2]])[0]
        train=np.flatnonzero((assignment!=fold)&(distance>buffer_m))
        if y[train].sum()<8 or (~y[train]).sum()<8 or not len(test):
            raise ValueError('Buffered fold lacks reviewed support')
        folds.append({'train_indices':train.tolist(),'test_indices':test.tolist()})
        for i,seed in enumerate(seeds):
            scores[i,test]=estimator(seed).fit(features[train],y[train]).predict_proba(features[test])[:,1]
    if not np.isfinite(scores).all():raise ValueError('Incomplete held-out predictions')
    diagnostics=[]
    for seed,score in zip(seeds,scores):
        pred=score>=threshold
        diagnostics.append({'seed':seed,'precision':float(precision_score(y,pred,zero_division=0)),
            'recall':float(recall_score(y,pred,zero_division=0)),'f1':float(f1_score(y,pred,zero_division=0)),
            'average_precision':float(average_precision_score(y,score)),
            'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,pred,labels=[False,True]).ravel().tolist()})
    models=[estimator(seed).fit(features,y)for seed in seeds]
    gated=scores.min(axis=0)>=threshold
    ensemble={'precision':float(precision_score(y,gated,zero_division=0)),
        'recall':float(recall_score(y,gated,zero_division=0)),'f1':float(f1_score(y,gated,zero_division=0)),
        'confusion_matrix_tn_fp_fn_tp':confusion_matrix(y,gated,labels=[False,True]).ravel().tolist()}
    return {'models':models,'threshold':threshold,'seeds':seeds}, {
        'runs':diagnostics,'ensemble_minimum_gate':ensemble,'held_out_scores':scores.tolist(),
        'reviewed_targets_track_binary':y.tolist(),'folds':folds,'buffer_m':buffer_m,'threshold':threshold,
        'scope':'One reviewed object area; no independent full-circuit/foliage validation; uncalibrated review scores.'}
