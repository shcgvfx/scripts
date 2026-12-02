import maya.cmds as cmds
import maya.api.OpenMaya as om
import math

# READ-ONLY topology analysis of ground:vanellope_face (nothing in the scene is changed).
# Landmarks come from the reference's own eye / mouth / eyebrow meshes; distances are reported in
# "eye-distance" units (ED = distance between the two eye centres) so the result can be reused on the monkey.
step = "start"
try:
    W = om.MSpace.kWorld
    FACE = "ground:vanellope_face"

    def shape_of(n):
        return cmds.listRelatives(n, shapes=True, fullPath=True, noIntermediate=True)[0]
    def dagp(n):
        sel = om.MSelectionList(); sel.add(shape_of(n)); return sel.getDagPath(0)
    def pts_of(n):
        return om.MFnMesh(dagp(n)).getPoints(W)
    def centre(pl):
        n = float(len(pl))
        return om.MPoint(sum(p.x for p in pl) / n, sum(p.y for p in pl) / n, sum(p.z for p in pl) / n)

    step = "read face mesh"
    dp = dagp(FACE); fn = om.MFnMesh(dp); P = fn.getPoints(W); NV = len(P)
    nbr = [None] * NV; val = [0] * NV; onb = [False] * NV
    it = om.MItMeshVertex(dp)
    while not it.isDone():
        i = it.index(); nbr[i] = list(it.getConnectedVertices()); val[i] = it.numConnectedEdges(); onb[i] = it.onBoundary(); it.next()

    step = "landmarks"
    eye_pts = pts_of("ground:vanellope_eye")
    cx_all = sum(p.x for p in eye_pts) / len(eye_pts)
    eyeR = centre([p for p in eye_pts if p.x > cx_all]); eyeL = centre([p for p in eye_pts if p.x <= cx_all])
    cx = (eyeR.x + eyeL.x) / 2.0
    ED = eyeR.distanceTo(eyeL)
    eye_r = (max(p.y for p in eye_pts) - min(p.y for p in eye_pts)) / 2.0
    mb = cmds.exactWorldBoundingBox("ground:vanellope_mouth")
    mouth = om.MPoint((mb[0] + mb[3]) / 2, (mb[1] + mb[4]) / 2, (mb[2] + mb[5]) / 2)
    mouth_hw = (mb[3] - mb[0]) / 2
    cand = [p for p in P if abs(p.x - cx) < 0.05 * ED and mouth.y < p.y < (eyeR.y + eyeL.y) / 2]
    nose = max(cand, key=lambda p: p.z) if cand else None
    fb = cmds.exactWorldBoundingBox(FACE)
    zc = (fb[2] + fb[5]) / 2.0
    chin_y = min(p.y for p in P if abs(p.x - cx) < 0.05 * ED and p.z > zc)
    print("LANDMARKS (ED=%.3f): eye radius %.2f ED, eye y %.2f, mouth y %.2f half-width %.2f ED, nose tip %s, chin y %.2f" % (
        ED, eye_r / ED, (eyeR.y + eyeL.y) / 2, mouth.y, mouth_hw / ED,
        ("y %.2f z %.2f" % (nose.y, nose.z)) if nose else "n/a", chin_y))

    def region(p):
        dx = p.x - cx
        if p.distanceTo(eyeR) < 1.7 * eye_r or p.distanceTo(eyeL) < 1.7 * eye_r:
            return "eye"
        if p.z > zc and abs(dx) < mouth_hw * 1.4 and abs(p.y - mouth.y) < 0.25 * ED:
            return "mouth"
        if nose and p.distanceTo(nose) < 0.3 * ED:
            return "nose"
        if abs(dx) > 0.95 * ED and p.z < (eyeR.z + zc) / 2 and p.y < eyeR.y + 0.3 * ED and p.y > chin_y:
            return "ear/side"
        if p.z <= zc:
            return "back/scalp"
        if p.y > max(eyeR.y, eyeL.y) + eye_r * 1.7:
            return "forehead/brow"
        if p.y < chin_y + 0.05 * ED:
            return "neck/under-jaw"
        if p.y < mouth.y - 0.25 * ED:
            return "chin/jaw"
        return "cheek"

    step = "border loops"
    bverts = set(i for i in range(NV) if onb[i])
    loops = []; seen = set()
    for s in bverts:
        if s in seen: continue
        comp = []; stack = [s]; seen.add(s)
        while stack:
            v = stack.pop(); comp.append(v)
            for n in nbr[v]:
                if n in bverts and n not in seen:
                    seen.add(n); stack.append(n)
        loops.append(comp)
    print("OPENINGS (border loops): %d" % len(loops))
    loop_info = []
    for comp in loops:
        c = centre([P[i] for i in comp])
        if c.distanceTo(eyeR) < 2 * eye_r: tag = "eye R"
        elif c.distanceTo(eyeL) < 2 * eye_r: tag = "eye L"
        elif c.distanceTo(mouth) < 0.4 * ED: tag = "mouth"
        else: tag = region(c)
        loop_info.append((tag, comp, c))
        print("  %-12s edges around opening: %d  centre y %.2f" % (tag, len(comp), c.y))

    step = "concentric rings"
    print("CONCENTRIC LOOPS around each opening (ring: verts, poles in ring, clean closed loop?, mean radius ED):")
    for tag, comp, c in loop_info:
        if tag not in ("eye R", "eye L", "mouth"):
            continue
        visited = set(comp); ring = list(comp); rows = []
        for k in range(1, 13):
            nxt = set()
            for v in ring:
                for n in nbr[v]:
                    if n not in visited: nxt.add(n)
            if not nxt: break
            visited |= nxt; ring = list(nxt)
            rs = set(ring)
            poles = [v for v in ring if val[v] != 4]
            closed = all(sum(1 for n in nbr[v] if n in rs) == 2 for v in ring)
            rad = sum(P[v].distanceTo(c) for v in ring) / len(ring) / ED
            rows.append("r%d:%d/%d%s/%.2f" % (k, len(ring), len(poles), "" if closed else "x", rad))
        print("  %-6s %s" % (tag, "  ".join(rows)))

    step = "poles"
    pole_tab = {}
    for i in range(NV):
        if onb[i] or val[i] == 4: continue
        key = (region(P[i]), "E%d" % val[i] if val[i] < 6 else "E6+")
        pole_tab[key] = pole_tab.get(key, 0) + 1
    print("POLES by region (E3 = 3-edge, E5 = 5-edge, interior only):")
    regs = sorted(set(k[0] for k in pole_tab))
    for r in regs:
        print("  %-15s %s" % (r, ", ".join("%s x%d" % (t, pole_tab[(r, t)]) for t in ("E3", "E5", "E6+") if (r, t) in pole_tab)))

    step = "density + non-quads"
    dens = {}; nq = {}
    fit = om.MItMeshPolygon(dp)
    while not fit.isDone():
        c = fit.center(W); r = region(om.MPoint(c))
        ids = fit.getVertices(); k = len(ids)
        el = sum(P[ids[j]].distanceTo(P[ids[(j + 1) % k]]) for j in range(k)) / k
        d = dens.setdefault(r, [0, 0.0]); d[0] += 1; d[1] += el
        if k != 4:
            nq[(r, k)] = nq.get((r, k), 0) + 1
        fit.next()
    gl = sum(v[1] for v in dens.values()) / sum(v[0] for v in dens.values())
    print("DENSITY by region (faces, avg edge length relative to whole head = 1.00; lower = denser):")
    for r in sorted(dens, key=lambda x: -dens[x][0]):
        print("  %-15s faces %4d  edge %.2f" % (r, dens[r][0], dens[r][1] / dens[r][0] / gl))
    print("NON-QUADS: %s" % (", ".join("%s %d-sided x%d" % (r, k, n) for (r, k), n in sorted(nq.items())) or "none"))

    step = "symmetry"
    sym = 0; tot = 0
    for i in range(0, NV, 5):
        m = om.MPoint(2 * cx - P[i].x, P[i].y, P[i].z)
        _, fid = fn.getClosestPoint(m, W)
        d = min(P[v].distanceTo(m) for v in fn.getPolygonVertices(fid))
        sym += d < 0.01 * ED; tot += 1
    print("SYMMETRY: %.0f%% of vertices have a mirror partner across x=%.2f" % (100.0 * sym / tot, cx))
    print("TOTAL: %d verts, %d faces" % (NV, fn.numPolygons))
except Exception as exc:
    print("FAILED at step %r: %s" % (step, exc))
    raise
