import maya.cmds as cmds
import maya.api.OpenMaya as om
import math

# Fix: MFnMesh has no .area() -> use polyEvaluate(worldArea=True).
# Relax test already showed relaxing makes v2 worse (0 rounds best), so it is skipped here.
# Builds |working|monkey_retopo_v2_refined from v2 (v2 kept, hidden), same faces/topology:
#  feature snap (move nearest vertex onto original ridges/tips) -> fold check -> light neighbour relax -> re-snap -> UVs.
step = "start"
try:
    SRC = "monkey_base"
    V2 = "|working|monkey_retopo_v2"
    NAME = "monkey_retopo_v2_refined"
    W = om.MSpace.kWorld

    def shape_of(n):
        return cmds.listRelatives(n, shapes=True, fullPath=True, noIntermediate=True)[0]
    def dag(n):
        sel = om.MSelectionList(); sel.add(shape_of(n)); return sel.getDagPath(0)
    def fnm(n):
        return om.MFnMesh(dag(n))
    def snap(n, uvs=False):
        cmds.transferAttributes(SRC, n, transferPositions=0 if uvs else 1, transferNormals=0,
                                transferUVs=2 if uvs else 0, transferColors=0, sampleSpace=0, searchMethod=3)
        cmds.delete(n, constructionHistory=True)
    def dev(n, every, tol):
        sp = fnm(SRC).getPoints(W); fr = fnm(n)
        ds = []; bands = {}
        for i in range(0, len(sp), every):
            d = sp[i].distanceTo(fr.getClosestPoint(sp[i], W)[0]); ds.append(d)
            if d > tol:
                k = int(sp[i].y // 2) * 2; bands[k] = bands.get(k, 0) + 1
        return sum(ds) / len(ds), max(ds), 100.0 * sum(1 for d in ds if d > tol) / len(ds), bands
    def quality(n):
        f = fnm(n); p = f.getPoints(W); tot = 0.0; cnt = 0; bad = 0
        for fi in range(f.numPolygons):
            ids = f.getPolygonVertices(fi); k = len(ids); worst = False
            for j in range(k):
                a = p[ids[j - 1]] - p[ids[j]]; b = p[ids[(j + 1) % k]] - p[ids[j]]
                if a.length() < 1e-9 or b.length() < 1e-9:
                    worst = True; continue
                ang = math.degrees(a.angle(b)); tot += abs(ang - 90.0); cnt += 1
                if ang < 45 or ang > 135: worst = True
            bad += worst
        return tot / max(cnt, 1), 100.0 * bad / f.numPolygons

    step = "check inputs"
    for n in (SRC, V2):
        if not cmds.objExists(n):
            raise RuntimeError("missing node: " + n)
    if cmds.objExists("|working|" + NAME):
        raise RuntimeError(NAME + " already exists")
    b = cmds.exactWorldBoundingBox(SRC); TOL = (b[4] - b[1]) * 0.01

    step = "baseline v2"
    d0 = dev(V2, 10, TOL); q0 = quality(V2)

    step = "build refined copy"
    ref = cmds.ls(cmds.duplicate(V2, name=NAME)[0], long=True)[0]

    step = "feature snap"
    fr = fnm(ref); rp = fr.getPoints(W); sp = fnm(SRC).getPoints(W)
    avg_edge = math.sqrt(cmds.polyEvaluate(shape_of(ref), worldArea=True) / fr.numPolygons)
    THR = TOL * 0.5
    moves = {}
    for i in range(0, len(sp), 2):
        cp, fid = fr.getClosestPoint(sp[i], W); d = sp[i].distanceTo(cp)
        if d < THR:
            continue
        ids = fr.getPolygonVertices(fid)
        v = min(ids, key=lambda x: rp[x].distanceTo(sp[i]))
        if rp[v].distanceTo(sp[i]) > 1.5 * avg_edge:
            continue
        if v not in moves or moves[v][0] < d:
            moves[v] = (d, sp[i])
    for v, (d, p) in moves.items():
        cmds.xform("%s.vtx[%d]" % (ref, v), ws=True, t=(p.x, p.y, p.z))
    print("feature snap: moved %d vertices (threshold %.3f cm, avg edge %.3f cm)" % (len(moves), THR, avg_edge))

    step = "fold check"
    fr = fnm(ref); fs = fnm(SRC); np_ = fr.getPoints(W)
    it = om.MItMeshVertex(dag(ref)); reverted = 0
    for v in list(moves.keys()):
        it.setIndex(v); folded = False
        for f in it.getConnectedFaces():
            ids = fr.getPolygonVertices(f)
            c = om.MPoint(sum(np_[i].x for i in ids) / len(ids), sum(np_[i].y for i in ids) / len(ids),
                          sum(np_[i].z for i in ids) / len(ids))
            if fr.getPolygonNormal(f, W) * fs.getClosestPointAndNormal(c, W)[1] < 0.0:
                folded = True; break
        if folded:
            o = rp[v]; cmds.xform("%s.vtx[%d]" % (ref, v), ws=True, t=(o.x, o.y, o.z)); reverted += 1; del moves[v]
    print("fold check: reverted %d vertices" % reverted)

    step = "relax neighbours + re-snap"
    it = om.MItMeshVertex(dag(ref)); ring = set()
    for v in moves:
        it.setIndex(v); ring.update(it.getConnectedVertices())
    ring -= set(moves)
    if ring:
        cmds.polyAverageVertex(["%s.vtx[%d]" % (ref, i) for i in ring], iterations=1, ch=False)
    snap(ref)
    print("relaxed %d neighbour vertices" % len(ring))

    step = "UVs + shading"
    snap(ref, uvs=True)
    rs = shape_of(ref)
    if "UVMap" in (cmds.polyUVSet(rs, q=True, allUVSets=True) or []):
        cmds.polyUVSet(rs, currentUVSet=True, uvSet="UVMap")
    cmds.polySoftEdge(ref, angle=180, ch=False)
    sgs = cmds.listConnections(shape_of(SRC), type="shadingEngine") or []
    if sgs:
        cmds.sets(ref, e=True, forceElement=sgs[0])

    step = "report"
    d1 = dev(ref, 10, TOL); q1 = quality(ref)
    for lbl, dd, qq, n in (("v2", d0, q0, V2), ("refined", d1, q1, ref)):
        print("%-8s faces %d | shape mean %.4f max %.3f over %.1f%% | angle dev %.1f deg, bad quads %.1f%%" %
              (lbl, cmds.polyEvaluate(shape_of(n), face=True), dd[0], dd[1], dd[2], qq[0], qq[1]))
        if dd[3]:
            print("   lost-shape by height: %s" % ", ".join("%d-%d: %d" % (k, k + 2, dd[3][k]) for k in sorted(dd[3])))
    if d1[0] > d0[0]:
        print("NOTE: refined shape error is higher than v2 - keep v2")
    cmds.setAttr(V2 + ".visibility", 0)
    cmds.select(ref, replace=True)
except Exception as exc:
    print("FAILED at step %r: %s" % (step, exc))
    raise
