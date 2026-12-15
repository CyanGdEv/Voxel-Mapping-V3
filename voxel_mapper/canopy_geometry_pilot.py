"""Opt-in canopy-driven branch reconstruction in local Minecraft x/y/z cells.

The caller supplies individually segmented measured foliage, first above-ground
root cell, and protected ride/structure clearance cells. No raw point is
classified here and no measured foliage is invented. Never place directly into
a production world: results are review candidates with separate provenance.
"""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import json

Cell = tuple[int, int, int]
OFFSETS = ((0, 1, 0), (-1, 0, 0), (1, 0, 0),
           (0, 0, -1), (0, 0, 1), (0, -1, 0))


def _cells(values):
    out = set()
    for p in values:
        if len(p) != 3 or any(type(v) is not int for v in p):
            raise ValueError("Expected integer local x/y/z cells")
        out.add(tuple(p))
    return out


def _adj(p):
    return ((p[0]+a, p[1]+b, p[2]+c) for a,b,c in OFFSETS)


def _d2(a, b):
    return sum((x-y)**2 for x,y in zip(a,b))


@dataclass(frozen=True)
class TreeCandidate:
    measured_foliage: frozenset[Cell]
    leaves: frozenset[Cell]
    logs: frozenset[Cell]
    fences: frozenset[Cell]
    withheld_foliage: frozenset[Cell]
    replaced_by_wood: frozenset[Cell]
    unserved_targets: tuple[Cell, ...]
    status: str


def reconstruct_tree(foliage, root, protected=(), *, max_targets=12,
                     min_target_spacing=3, max_cells=100_000,
                     max_trunk_height=64, seed=""):
    """Generate a sparse, six-connected skeleton from one measured crown.

    Root must be a supplied first free cell above ground. All coordinates
    must already share one metre grid and vertical datum. Protected cells
    include the full ride envelope, buildings and neighbouring trunks.
    A one-cell halo allows small gaps inside the measured canopy to be
    bridged; larger disconnected regions are explicitly left unsupported.
    """
    if any(type(n) is not int or n < 1 for n in
           (max_targets,min_target_spacing,max_cells,max_trunk_height)):
        raise ValueError("Limits must be positive integers")
    if max_targets > 64 or max_cells > 500_000:
        raise ValueError("Review pilot budget exceeded")
    measured = _cells(foliage)
    root = next(iter(_cells([root])))
    blocked = _cells(protected)
    if len(measured) > max_cells:
        raise ValueError("Canopy exceeds review budget")
    withheld = measured & blocked
    crown = measured - blocked
    def result(logs=(), fences=(), missed=(), status="candidate"):
        logs, fences = set(logs), set(fences)
        wood = logs | fences
        return TreeCandidate(frozenset(measured),frozenset(crown-wood),
            frozenset(logs),frozenset(fences),frozenset(withheld),
            frozenset(crown & wood),tuple(missed),status)
    if not crown or root in blocked:
        return result(status="empty_or_blocked_root")
    if min(p[1] for p in crown) < root[1]:
        return result(status="crown_below_root_review")
    if max(p[1] for p in crown)-root[1] > max_trunk_height:
        return result(status="height_budget_review")
    # Choose a lower, central attachment closest to the root's vertical axis.
    low = sorted(p[1] for p in crown)[len(crown)//4]
    anchor = min((p for p in crown if p[1]<=low),
                 key=lambda p: (_d2(p,root),p))
    allowed = set(crown)
    for p in crown:
        allowed.update(q for q in _adj(p) if q[1]>=root[1])
        if len(allowed)>max_cells:
            raise ValueError("Canopy halo exceeds review budget")
    # Narrow trunk corridor below the crown, not a filled bounding box.
    for y in range(root[1],anchor[1]+1):
        allowed.add((root[0],y,root[2]))
        for a,_,c in OFFSETS[1:5]:
            allowed.add((root[0]+a,y,root[2]+c))
    if len(allowed)>max_cells:
        raise ValueError("Trunk corridor exceeds review budget")
    allowed.difference_update(blocked)
    if root not in allowed:
        return result(status="blocked_root")
    # BFS rooted at the trunk, bounded by the allowed cell budget.
    parent = {root: None}
    queue = deque([root])
    while queue:
        p=queue.popleft()
        for q in _adj(p):
            if q in allowed and q not in parent:
                parent[q]=p
                queue.append(q)
    if anchor not in parent:
        return result(missed=(anchor,),status="trunk_disconnected_review")
    def path(p):
        nodes=[]
        while p is not None:
            nodes.append(p)
            p=parent[p]
        return nodes
    trunk=set(path(anchor))
    # Farthest-point sampling yields individual canopy lobes. Seed only
    # resolves equal-distance choices, with stable order across workers.
    targets=[anchor]
    remaining=set(crown)-{anchor}
    distances={p:_d2(p,anchor) for p in remaining}
    def tie(p):
        return sha256(f"{seed}:{p}".encode()).digest()
    while remaining and len(targets)<max_targets:
        far=max(distances[p] for p in remaining)
        if far < min_target_spacing**2:
            break
        target=min((p for p in remaining if distances[p]==far),key=tie)
        targets.append(target)
        remaining.remove(target)
        for p in remaining:
            distances[p]=min(distances[p],_d2(p,target))
    missed=[]
    branches=set()
    for target in targets[1:]:
        if target not in parent:
            missed.append(target)
        else:
            # End one cell before the leaf target where possible.
            chain=path(target)
            branches.update(chain[1:] if len(chain)>1 else chain)
    # Report any disconnected crown cells even if not sampled as targets.
    disconnected=crown-parent.keys()
    if disconnected and not missed:
        missed.append(min(disconnected))
    wood=trunk|branches
    # Smaller crowns use fences even for their trunk; larger ones use logs
    # below the canopy, with thinner fences through the crown.
    large=len(crown)>=80 and max(p[1] for p in crown)-root[1]>=6
    logs={p for p in trunk if large and p[1]<anchor[1]}
    fences=wood-logs
    return result(logs,fences,missed,
                  "partial_review" if missed or withheld else "candidate")


def main():
    """Read explicit segmented local-grid JSON; emit deterministic review JSON."""
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    raw=args.input.read_bytes()
    data=json.loads(raw)
    if data.get("frame")!="local_minecraft_xyz_1m" or not data.get("source_id"):
        raise ValueError("Explicit local frame and source_id required")
    ids=set()
    protected=_cells(data.get("protected",[]))
    rows=[]
    all_crowns=set()
    items=[]
    for item in data["trees"]:
        tree_id=item["id"]
        if not isinstance(tree_id,str) or not tree_id or tree_id in ids:
            raise ValueError("Tree IDs must be unique nonempty strings")
        ids.add(tree_id)
        crown=_cells(item["foliage"])
        if all_crowns & crown:
            raise ValueError("Overlapping crown ownership requires segmentation review")
        all_crowns.update(crown)
        items.append((tree_id,item,crown))
    for tree_id,item,crown in sorted(items,key=lambda x:x[0]):
        other_crowns=all_crowns-crown
        r=reconstruct_tree(crown,item["root"],protected|other_crowns,seed=tree_id)
        row={k:sorted(v) if isinstance(v,(frozenset,tuple)) else v
             for k,v in vars(r).items()}
        row.update(id=tree_id,root=item["root"],wood_provenance="procedural_unaccepted")
        rows.append(row)
        protected.update(r.logs|r.fences)
    output={"frame":data["frame"],"source_id":data["source_id"],
            "input_sha256":sha256(raw).hexdigest(),"review_only":True,
            "trees":rows}
    args.output.write_text(json.dumps(output,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    main()
