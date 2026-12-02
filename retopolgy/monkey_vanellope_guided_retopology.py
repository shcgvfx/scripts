import maya.cmds as cmds
import maya.mel as mel
import maya.api.OpenMaya as om
import math

# Agent guide: Click 사각형 여러 번 더하기, drag one rectangle over the target mesh,
# then click 현재 사각형 추가. Repeat up to the adjustable limit (default 20).
# Click 누적 선택 보기 to inspect, then the region's 추가 등록 to union with
# existing faces, or 교체 등록 to replace them. Additional registration requires
# a nonempty rectangle buffer; inspect from multiple views for obscured faces.
# Successful registration clears the buffer. Use 누적 초기화 to discard it.
# Each drag is a fresh selection; overlaps are deduplicated. Rectangle selection
# can include obscured or overlapping geometry: inspect from multiple views.
# Select pupil vertices separately using 정점 선택 and 눈동자 중심 등록.

# Vanellope-reference guided monkey retopology for Maya 2027.
# The reference analysis is read-only. Retopology is performed on a duplicate of monkey_base;
# anatomical regions are registered on monkey_base so the different monkey proportions are respected.
# Why v3 froze with a big face area:
#   (a) every "grow by one ring" step converted thousands of component NAMES through Maya commands, dozens of times,
#   (b) Retopologize always ran on the WHOLE 174k-triangle monkey even when only the face was wanted,
#   (c) shape checks / feature snap scanned all 87k source vertices.
# v4: topology is read once into index tables (cached) and all ring/border maths is plain index work;
#     in "얼굴 영역만 교체" mode only the face area (+ a margin) is cut out, capped and retopologized (much smaller input),
#     then trimmed back to the face, snapped, and stitched into the kept mesh. Checks use only face-area points.
#     A progress window shows each step; press Esc to cancel between steps. Run = one undo step; inputs are never modified.

RTD_WIN = "guidedRetopoWin"
RTD = {"ui": {}, "topo": None, "rect_faces": set(), "rect_count": 0, "rect_target": None, "rect_active": False}
RTD_EYES = [("eye_L", u"왼쪽 눈"), ("eye_R", u"오른쪽 눈")]
RTD_PARTS = [("mouth", u"입", 3), ("nose", u"코", 1), ("ear_L", u"귀 (왼쪽)", 1), ("ear_R", u"귀 (오른쪽)", 1), ("hair", u"머리카락 경계", 1)]
W_SPACE = om.MSpace.kWorld

def rtd_find_reference_mesh(token):
    """Find a unique polygon transform by a short-name token, including namespaces."""
    matches = []
    for node in cmds.ls("*" + token + "*", type="transform", long=True) or []:
        shapes = cmds.listRelatives(node, shapes=True, fullPath=True, noIntermediate=True) or []
        if any(cmds.nodeType(s) == "mesh" for s in shapes):
            matches.append(node)
    # Prefer exact leaf-name matches (namespaces are allowed).
    exact = [n for n in matches if n.rsplit("|", 1)[-1].split(":")[-1].lower() == token.lower()]
    if len(exact) == 1:
        return exact[0]
    if len(matches) == 1:
        return matches[0]
    return None

def rtd_analyze_reference(*_):
    """Read Vanellope mesh bounds, topology, edge density and normal-change curvature proxy."""
    try:
        field = RTD["ui"].get("reference")
        root = cmds.textFieldButtonGrp(field, q=True, text=True).strip() if field else "vanellope_reference"
        if not root or not cmds.objExists(root):
            root = ""
        def find(token):
            if root:
                candidates = cmds.listRelatives(root, allDescendents=True, type="transform", fullPath=True) or []
                candidates += [root]
                hits = [n for n in candidates if n.rsplit("|", 1)[-1].split(":")[-1].lower() == token.lower()
                        and (cmds.listRelatives(n, shapes=True, type="mesh", fullPath=True, noIntermediate=True) or [])]
                if len(hits) == 1:
                    return hits[0]
            return rtd_find_reference_mesh(token)

        face = find("vanellope_face")
        if not face:
            raise RuntimeError(u"vanellope_face 메시를 찾지 못했습니다. 참조 그룹 이름/네임스페이스를 확인하세요.")
        sh = cmds.listRelatives(face, shapes=True, type="mesh", fullPath=True, noIntermediate=True)[0]
        sel = om.MSelectionList(); sel.add(sh); dag = sel.getDagPath(0); fn = om.MFnMesh(dag)
        pts = fn.getPoints(W_SPACE)
        bb = cmds.exactWorldBoundingBox(face)
        eye = find("vanellope_eye"); mouth = find("vanellope_mouth")
        report = [u"[바닐로피 참조 분석] %s" % face]
        report.append(u"얼굴: %d 정점 / %d 면 / 월드 크기 %.3f × %.3f × %.3f" %
                      (fn.numVertices, fn.numPolygons, bb[3]-bb[0], bb[4]-bb[1], bb[5]-bb[2]))
        counts = {3: 0, 4: 0, 5: 0, "other": 0}; lengths = []
        itp = om.MItMeshPolygon(dag)
        while not itp.isDone():
            n = itp.polygonVertexCount(); counts[n if n in (3,4,5) else "other"] += 1
            ids = itp.getVertices()
            for j, vid in enumerate(ids):
                lengths.append(pts[vid].distanceTo(pts[ids[(j+1) % len(ids)]]))
            itp.next()
        mean_edge = sum(lengths) / max(1, len(lengths))
        report.append(u"면 구성: 사각 %d / 삼각 %d / 오각 %d / 기타 %d" %
                      (counts[4], counts[3], counts[5], counts["other"]))
        report.append(u"평균 폴리곤 변 길이: %.5f (월드 단위)" % mean_edge)
        if eye:
            epts = om.MFnMesh(rtd_dag(eye)).getPoints(W_SPACE)
            midx = sum(p.x for p in epts) / max(1, len(epts))
            left = [p for p in epts if p.x <= midx]; right = [p for p in epts if p.x > midx]
            if left and right:
                lc = om.MPoint(sum(p.x for p in left)/len(left), sum(p.y for p in left)/len(left), sum(p.z for p in left)/len(left))
                rc = om.MPoint(sum(p.x for p in right)/len(right), sum(p.y for p in right)/len(right), sum(p.z for p in right)/len(right))
                ed = lc.distanceTo(rc)
                report.append(u"눈: 중심 간격 %.4f, 반지름 기준 단위 ED (두 눈 중심 간격)" % ed)
        else:
            ed = None
            report.append(u"눈 메시를 찾지 못해 ED 기준 치수는 생략했습니다.")
        if mouth:
            mb = cmds.exactWorldBoundingBox(mouth)
            mw = mb[3] - mb[0]
            report.append(u"입: 바운딩 폭 %.4f%s" % (mw, (u" (%.3f ED)" % (mw/ed)) if ed else ""))
        else:
            report.append(u"입 메시를 찾지 못해 입 치수는 생략했습니다.")
        # Normals on adjacent faces provide a scale-independent surface-bend proxy.
        itv = om.MItMeshVertex(dag); bends = []
        while not itv.isDone():
            faces = itv.getConnectedFaces()
            if len(faces) >= 2:
                ns = [fn.getPolygonNormal(f, W_SPACE) for f in faces]
                bends.append(max(1.0 - max(-1.0, min(1.0, ns[i] * ns[j])) for i in range(len(ns)) for j in range(i+1, len(ns))))
            itv.next()
        report.append(u"곡면 변화 지표(인접 면 법선 차이): 평균 %.4f / 상위 10%% %.4f" %
                      (sum(bends)/max(1,len(bends)), sorted(bends)[int(.9*(len(bends)-1))] if bends else 0.0))
        for label, token in ((u"눈", "vanellope_eye"), (u"코", "vanellope_nose"),
                             (u"입", "vanellope_mouth"), (u"머리카락", "hair")):
            obj = eye if token == "vanellope_eye" else mouth if token == "vanellope_mouth" else find(token)
            if obj:
                obb = cmds.exactWorldBoundingBox(obj)
                osh = cmds.listRelatives(obj, shapes=True, type="mesh", fullPath=True, noIntermediate=True)[0]
                ofn = om.MFnMesh(rtd_dag(osh))
                report.append(u"%s 메시: %s | %d 면 | 크기 %.3f × %.3f × %.3f" %
                              (label, obj.rsplit("|",1)[-1], ofn.numPolygons, obb[3]-obb[0], obb[4]-obb[1], obb[5]-obb[2]))
        text = "\n".join(report)
        rtd_log(text)
        cmds.inViewMessage(amg=u"참조 분석 완료 — Script Editor와 도구 로그를 확인하세요.", pos="topCenter", fade=True)
    except Exception as exc:
        rtd_log(u"참조 분석 실패: %s" % exc)
        cmds.warning(u"바닐로피 분석 실패: %s" % exc)

def rtd_log(msg):
    print(msg)
    f = RTD["ui"].get("log")
    if f and cmds.scrollField(f, exists=True):
        cmds.scrollField(f, e=True, insertionPosition=0, insertText=msg + "\n")

def rtd_conv(items, **kw):
    items = [i for i in (items or []) if i]
    return (cmds.polyListComponentConversion(items, **kw) or []) if items else []

def rtd_mesh(t, what):
    if not t or not cmds.objExists(t):
        raise RuntimeError(u"%s 없음: %s" % (what, t))
    sh = cmds.listRelatives(t, shapes=True, fullPath=True, noIntermediate=True) or []
    if not sh or cmds.nodeType(sh[0]) != "mesh":
        raise RuntimeError(u"%s가 폴리곤 메시가 아님: %s" % (what, t))
    return cmds.ls(t, long=True)[0], sh[0]

def rtd_target():
    return rtd_mesh(cmds.textFieldButtonGrp(RTD["ui"]["target"], q=True, text=True).strip(), u"대상 메시")

def rtd_default_base():
    for name in ("monkey_retopo_v2_refined", "monkey_retopo_v2", "monkey_retopo"):
        matches = cmds.ls(name, type="transform", long=True) or []
        if len(matches) == 1:
            try:
                return rtd_mesh(matches[0], u"유지할 기존 메시")[0]
            except RuntimeError:
                pass
    return ""

def rtd_dag(node):
    sh = node if cmds.nodeType(node) == "mesh" else cmds.listRelatives(node, shapes=True, fullPath=True, noIntermediate=True)[0]
    sel = om.MSelectionList(); sel.add(sh); return sel.getDagPath(0)

def rtd_set(key):
    return "retopoGuide_" + key

def rtd_set_ids(key, comp="f"):
    s = rtd_set(key)
    if not cmds.objExists(s):
        return set()
    out = set()
    for m in cmds.sets(s, q=True) or []:
        if (".%s[" % comp) not in m:
            continue
        sel = om.MSelectionList(); sel.add(m)
        dp, co = sel.getComponent(0)
        out.update(om.MFnSingleIndexedComponent(co).getElements())
    return out

def rtd_refresh(key):
    lbl = RTD["ui"].get("cnt_" + key)
    if lbl and cmds.text(lbl, exists=True):
        pup = key.endswith("_pupil")
        n = len(rtd_set_ids(key, "vtx" if pup else "f"))
        cmds.text(lbl, e=True, label=(u"%d %s" % (n, u"정점" if pup else u"면")) if n else u"미지정")

def rtd_selected_comps():
    t, sh = rtd_target()
    return [c for c in (cmds.ls(sl=True, long=True) or []) if "." in c and (cmds.ls(c.split(".")[0], long=True) or [""])[0] in (t, sh)]

def rtd_rect_status():
    label = RTD["ui"].get("rect_status")
    if label and cmds.text(label, exists=True):
        limit = cmds.intField(RTD["ui"]["rect_limit"], q=True, value=True)
        cmds.text(label, e=True, label=u"사각형 %d / %d | 누적 %d 면" % (RTD["rect_count"], limit, len(RTD["rect_faces"])))

def rtd_rect_clear(*_):
    RTD.update(rect_faces=set(), rect_count=0, rect_target=None, rect_active=False)
    rtd_rect_status()

def rtd_rect_start(*_):
    try:
        t, _ = rtd_target(); rtd_rect_clear()
        RTD.update(rect_target=t, rect_active=True)
        cmds.select(t, replace=True); cmds.hilite(t); cmds.selectMode(component=True)
        cmds.selectType(facet=True); mel.eval("SelectTool"); cmds.select(clear=True)
        rtd_rect_status()
        rtd_log(u"사각형 드래그 후 [현재 사각형 추가]를 누르세요.")
    except Exception as exc:
        cmds.warning(str(exc))

def rtd_rect_add(*_):
    try:
        if not RTD["rect_active"] or rtd_target()[0] != RTD["rect_target"]:
            raise RuntimeError(u"대상을 확인하고 사각형 누적을 시작하세요.")
        if RTD["rect_count"] >= cmds.intField(RTD["ui"]["rect_limit"], q=True, value=True):
            raise RuntimeError(u"사각형 한도에 도달했습니다.")
        ids = set()
        for comp in rtd_conv(rtd_selected_comps(), toFace=True):
            selection = om.MSelectionList(); selection.add(comp)
            _, component = selection.getComponent(0)
            ids.update(om.MFnSingleIndexedComponent(component).getElements())
        if not ids:
            raise RuntimeError(u"선택된 대상 면이 없습니다. 사각형을 드래그하세요.")
        RTD["rect_faces"].update(ids); RTD["rect_count"] += 1
        cmds.select(clear=True); rtd_rect_status()
    except Exception as exc:
        cmds.warning(str(exc))

def rtd_rect_show(*_):
    try:
        if not RTD["rect_faces"] or rtd_target()[0] != RTD["rect_target"]:
            raise RuntimeError(u"누적 면이 없거나 대상이 변경되었습니다.")
        cmds.select(rtd_ranges(RTD["rect_target"], "f", RTD["rect_faces"]), replace=True)
    except Exception as exc:
        cmds.warning(str(exc))

def rtd_store(key, comps, append=False):
    if not comps:
        cmds.warning(u"등록할 요소가 없습니다."); return
    s = rtd_set(key)
    if cmds.objExists(s):
        if append:
            target_node = rtd_dag(rtd_target()[0]).node()
            for member in cmds.sets(s, q=True) or []:
                selection = om.MSelectionList(); selection.add(member)
                dag, component = selection.getComponent(0)
                if dag.node() != target_node or component.apiType() != om.MFn.kMeshPolygonComponent:
                    raise RuntimeError(u"기존 영역에 다른 메시 또는 면이 아닌 요소가 있어 추가할 수 없습니다.")
        else:
            cmds.sets(clear=s)
        cmds.sets(comps, add=s)
    else:
        cmds.sets(comps, name=s)
    rtd_refresh(key)

def rtd_register(key, append=False):
    try:
        if append and not RTD["rect_active"]:
            raise RuntimeError(u"사각형 누적을 시작하고 면을 추가한 뒤 [추가 등록]을 누르세요.")
        if RTD["rect_active"]:
            if rtd_target()[0] != RTD["rect_target"]:
                raise RuntimeError(u"대상이 변경되었습니다. 다시 시작하세요.")
            comps = rtd_ranges(RTD["rect_target"], "f", RTD["rect_faces"])
        else:
            comps = rtd_selected_comps()
        if not comps:
            cmds.warning(u"대상 메시(monkey_base)의 면을 먼저 선택하세요."); return
        rtd_store(key, rtd_conv(comps, toFace=True), append=append)
        rtd_log(u"[%s] %d 면 %s" % (key, len(rtd_set_ids(key)), u"추가 등록 완료 (합계)" if append else u"교체 등록"))
        if RTD["rect_active"]:
            rtd_rect_clear()
    except Exception as e:
        cmds.warning(str(e))

def rtd_register_pupil(key):
    try:
        vts = cmds.ls(rtd_conv(rtd_selected_comps(), toVertex=True), flatten=True)
        if not vts:
            cmds.warning(u"눈동자 중심 정점 1개를 선택하세요."); return
        if len(vts) > 1:
            pts = [cmds.pointPosition(v, world=True) for v in vts]
            c = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
            vts = [min(vts, key=lambda v: sum((a - b) ** 2 for a, b in zip(cmds.pointPosition(v, world=True), c)))]
        rtd_store(key + "_pupil", vts)
        rtd_log(u"[%s] 눈동자 중심: %s" % (key, vts[0].split(".")[-1]))
    except Exception as e:
        cmds.warning(str(e))

def rtd_show(key):
    if cmds.objExists(rtd_set(key)):
        cmds.select(rtd_set(key), replace=True)

def rtd_clear(key):
    if cmds.objExists(rtd_set(key)):
        cmds.delete(rtd_set(key))
    rtd_refresh(key)

def rtd_tool(kind):
    try:
        rtd_rect_clear()
        t, sh = rtd_target()
        cmds.select(t, replace=True); cmds.hilite(t); cmds.selectMode(component=True)
        if kind == "face":
            cmds.selectType(facet=True); mel.eval("LassoTool"); rtd_log(u"면 + 올가미 켜짐")
        else:
            cmds.selectType(vertex=True); mel.eval("SelectTool"); rtd_log(u"정점 선택 켜짐: 눈동자 중심 정점 1개 클릭")
    except Exception as e:
        cmds.warning(str(e))

# ---------------- index-based topology (read once, cached) ----------------
def rtd_topo(shape):
    fn = om.MFnMesh(rtd_dag(shape))
    key = (shape, fn.numPolygons, fn.numVertices, fn.numEdges)
    t = RTD.get("topo")
    if t and t["key"] == key:
        return t
    fv = [None] * fn.numPolygons; fe = [None] * fn.numPolygons
    it = om.MItMeshPolygon(rtd_dag(shape))
    while not it.isDone():
        i = it.index(); fv[i] = list(it.getVertices()); fe[i] = list(it.getEdges()); it.next()
    vf = [[] for _ in range(fn.numVertices)]
    for f, vs in enumerate(fv):
        for v in vs:
            vf[v].append(f)
    ev = [None] * fn.numEdges
    eit = om.MItMeshEdge(rtd_dag(shape))
    while not eit.isDone():
        ev[eit.index()] = (eit.vertexId(0), eit.vertexId(1)); eit.next()
    t = {"key": key, "fv": fv, "fe": fe, "vf": vf, "ev": ev, "nf": fn.numPolygons}
    RTD["topo"] = t
    return t

def rtd_layers(T, start, stop=None, maxl=60):
    L = dict((f, 0) for f in start); front = list(start); k = 0
    remaining = (set(stop) - set(start)) if stop else None
    fv, vf = T["fv"], T["vf"]
    while front and k < maxl:
        if remaining is not None and not remaining:
            break
        k += 1; nxt = []
        for f in front:
            for v in fv[f]:
                for g in vf[v]:
                    if g not in L:
                        L[g] = k; nxt.append(g)
                        if remaining is not None:
                            remaining.discard(g)
        front = nxt
    return L

def rtd_border_e(T, S):
    cnt = {}
    fe = T["fe"]
    for f in S:
        for e in fe[f]:
            cnt[e] = cnt.get(e, 0) + 1
    return [e for e, c in cnt.items() if c == 1]

def rtd_ranges(node, comp, ids):
    ids = sorted(set(ids)); out = []; i = 0
    while i < len(ids):
        j = i
        while j + 1 < len(ids) and ids[j + 1] == ids[j] + 1:
            j += 1
        out.append("%s.%s[%d:%d]" % (node, comp, ids[i], ids[j])); i = j + 1
    return out

def rtd_eye_guides(T, fnS, dup, key, rings, pupil_rings, spokes):
    outer = rtd_set_ids(key); ball = rtd_set_ids(key + "_ball"); pupil = sorted(rtd_set_ids(key + "_pupil", "vtx"))
    if not outer and not ball:
        return set(), None
    if not outer:
        outer = set(rtd_layers(T, ball, None, 6))
    outer |= ball
    E = set(rtd_border_e(T, outer)); info = []
    if ball:
        E.update(rtd_border_e(T, ball))
        L = rtd_layers(T, ball, outer, 60)
        rows = max([L.get(f, 0) for f in outer] or [0])
        for k in range(1, rings + 1):
            want = int(round(k * rows / float(rings + 1)))
            if want > 0:
                E.update(rtd_border_e(T, set(f for f, l in L.items() if l <= want) & outer))
        info.append(u"눈 테두리 + 고리 %d (%d줄)" % (rings, rows))
    if pupil:
        p = pupil[0]; core = set(T["vf"][p])
        if ball:
            L = rtd_layers(T, core, ball, 60)
            rows_p = max([L.get(f, 0) for f in ball] or [0])
            for k in range(1, pupil_rings + 1):
                want = max(1, int(round(k * rows_p / float(pupil_rings + 1))))
                E.update(rtd_border_e(T, set(f for f, l in L.items() if l <= want)))
            info.append(u"눈동자 고리 %d" % pupil_rings)
        pc = fnS.getPoint(p, W_SPACE); n = fnS.getVertexNormal(p, True, W_SPACE)
        a = om.MVector(0, 1, 0) if abs(n.y) < 0.9 else om.MVector(1, 0, 0)
        u = (a ^ n).normal(); v = n ^ u
        bv = set()
        for e in rtd_border_e(T, outer):
            bv.update(T["ev"][e])
        ang = []
        for b in bv:
            d = fnS.getPoint(b, W_SPACE) - pc
            ang.append((math.atan2(d * v, d * u), b))
        made = 0
        # Maya 2027 rejects noSelection combined with shortestEdgePath. Restore
        # the active selection once after computing paths instead.
        old_selection = om.MGlobal.getActiveSelectionList()
        try:
            for j in range(spokes if ang else 0):
                tgt = -math.pi + 2 * math.pi * j / spokes
                b = min(ang, key=lambda t: abs(math.atan2(math.sin(t[0] - tgt), math.cos(t[0] - tgt))))[1]
                path = cmds.polySelect(dup, shortestEdgePath=(p, b)) or []
                if path:
                    E.update(path); made += 1
        finally:
            om.MGlobal.setActiveSelectionList(old_selection)
        info.append(u"방사선 %d" % made)
    return E, u", ".join(info)

def rtd_part_guides(T, key, rings, spacing):
    S = rtd_set_ids(key)
    if not S:
        return set()
    L = rtd_layers(T, S, None, spacing * max(0, rings - 1))
    E = set()
    for k in range(max(1, rings)):
        E.update(rtd_border_e(T, set(f for f, l in L.items() if l <= k * spacing)))
    return E

# ---------------- shape helpers ----------------
def rtd_feature_snap(src_pts, dst, tol, fnS):
    dp = rtd_dag(dst); fr = om.MFnMesh(dp); rp = fr.getPoints(W_SPACE)
    avg_edge = math.sqrt(cmds.polyEvaluate(dst, worldArea=True) / max(1, fr.numPolygons))
    moves = {}
    for sp in src_pts:
        cp, fid = fr.getClosestPoint(sp, W_SPACE); d = sp.distanceTo(cp)
        if d < tol * 0.5: continue
        v = min(fr.getPolygonVertices(fid), key=lambda x: rp[x].distanceTo(sp))
        if rp[v].distanceTo(sp) <= 1.5 * avg_edge and (v not in moves or moves[v][0] < d):
            moves[v] = (d, sp)
    for v, (d, p) in moves.items():
        cmds.xform("%s.vtx[%d]" % (dst, v), ws=True, t=(p.x, p.y, p.z))
    fr = om.MFnMesh(dp); npnt = fr.getPoints(W_SPACE); it = om.MItMeshVertex(dp); rev = 0
    for v in list(moves):
        it.setIndex(v)
        for f in it.getConnectedFaces():
            ids = fr.getPolygonVertices(f)
            c = om.MPoint(sum(npnt[i].x for i in ids) / len(ids), sum(npnt[i].y for i in ids) / len(ids), sum(npnt[i].z for i in ids) / len(ids))
            if fr.getPolygonNormal(f, W_SPACE) * fnS.getClosestPointAndNormal(c, W_SPACE)[1] < 0:
                o = rp[v]; cmds.xform("%s.vtx[%d]" % (dst, v), ws=True, t=(o.x, o.y, o.z)); rev += 1
                break
    return len(moves) - rev

def rtd_fix_normals(mesh, fnS):
    fd = om.MFnMesh(rtd_dag(mesh)); pts = fd.getPoints(W_SPACE); good = tot = 0
    for i in range(0, len(pts), 10):
        good += (fd.getVertexNormal(i, True, W_SPACE) * fnS.getClosestPointAndNormal(pts[i], W_SPACE)[1]) > 0; tot += 1
    if tot and good < tot * 0.5:
        cmds.polyNormal(mesh, normalMode=0, ch=False)

def rtd_finish(mesh, sh):
    cmds.polySoftEdge(mesh, angle=180, ch=False)
    cmds.transferAttributes(sh, mesh, transferPositions=0, transferNormals=0, transferUVs=2, transferColors=0, sampleSpace=0, searchMethod=3)
    cmds.delete(mesh, constructionHistory=True)
    msh = cmds.listRelatives(mesh, shapes=True, fullPath=True)[0]
    uvs = cmds.polyUVSet(sh, q=True, allUVSets=True) or []
    if uvs and uvs[0] in (cmds.polyUVSet(msh, q=True, allUVSets=True) or []):
        cmds.polyUVSet(msh, currentUVSet=True, uvSet=uvs[0])
    # A single mesh can have many per-face materials. Map each result face to
    # the closest original face instead of applying one arbitrary material.
    src_dag = rtd_dag(sh); src = om.MFnMesh(src_dag)
    shaders, shader_ids = src.getConnectedShaders(src_dag.instanceNumber())
    dst = om.MItMeshPolygon(rtd_dag(mesh)); groups = {}; missing = 0
    while not dst.isDone():
        _, source_face = src.getClosestPoint(dst.center(W_SPACE), W_SPACE)
        shader_index = shader_ids[source_face]
        if 0 <= shader_index < len(shaders):
            sg = om.MFnDependencyNode(shaders[shader_index]).name()
            groups.setdefault(sg, []).append(dst.index())
        else:
            missing += 1
        dst.next()
    for sg, faces in groups.items():
        cmds.sets(rtd_ranges(mesh, "f", faces), e=True, forceElement=sg)
    rtd_log(u"  재질: 원본 면 기준 %d개 그룹 지정, 미지정 %d면" % (len(groups), missing))
    if missing:
        cmds.warning(u"원본에 재질이 없는 면이 있어 결과의 일부 재질을 자동 지정하지 못했습니다.")

def rtd_faces_where(mesh, test, bbox=None):
    out = set(); it = om.MItMeshPolygon(rtd_dag(mesh))
    while not it.isDone():
        c = om.MPoint(it.center(W_SPACE))
        if (bbox is None or bbox.contains(c)) and test(c):
            out.add(it.index())
        it.next()
    return out

def rtd_border_loops(mesh):
    dp = rtd_dag(mesh); P = om.MFnMesh(dp).getPoints(W_SPACE); adj = {}
    it = om.MItMeshEdge(dp)
    while not it.isDone():
        if it.onBoundary():
            a, b = it.vertexId(0), it.vertexId(1)
            adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
        it.next()
    seen = set(); loops = []
    for s in adj:
        if s in seen: continue
        loop = [s]; seen.add(s); prev = None; cur = s
        while True:
            nx = [n for n in adj[cur] if n != prev and (n not in seen or n == s)]
            if not nx or nx[0] == s: break
            prev, cur = cur, nx[0]; loop.append(cur); seen.add(cur)
        if len(loop) >= 3:
            loops.append([om.MPoint(P[i]) for i in loop])
    return loops

def rtd_clip_region(mesh, fnS, region, bbox):
    keep = rtd_faces_where(mesh, lambda c: fnS.getClosestPoint(c, W_SPACE)[1] in region, bbox)
    if not keep:
        return False
    drop = set(range(cmds.polyEvaluate(mesh, face=True))) - keep
    if drop:
        cmds.delete(rtd_ranges(mesh, "f", drop))
    # Do not remove an extra face ring here: it can erase narrow eye, nostril,
    # or mouth islands and collapse several valid patch boundaries into one.
    return True

def rtd_choose_region_patch(patch, base, fnS, T, region, bbox):
    """Map the exact base cut back to source faces before trimming the patch."""
    last = None
    for layers in range(3):
        candidate = set(rtd_layers(T, region, maxl=layers))
        ptmp = cmds.ls(cmds.duplicate(patch, name="_rtd_patch_check")[0], long=True)[0]
        btmp = cmds.ls(cmds.duplicate(base, name="_rtd_base_check")[0], long=True)[0]
        try:
            bcut = rtd_faces_where(btmp, lambda c: fnS.getClosestPoint(c, W_SPACE)[1] in candidate, bbox)
            if not bcut:
                cmds.delete(ptmp, btmp); continue
            # The base can have much coarser topology than the registered
            # source. Project its actual cut-face centers back to source IDs,
            # then use those same IDs to clip the remeshed patch.
            base_region = set()
            bit = om.MItMeshPolygon(rtd_dag(btmp))
            while not bit.isDone():
                if bit.index() in bcut:
                    base_region.add(fnS.getClosestPoint(bit.center(W_SPACE), W_SPACE)[1])
                bit.next()
            if not rtd_clip_region(ptmp, fnS, base_region, bbox):
                cmds.delete(ptmp, btmp); continue
            cmds.delete(rtd_ranges(btmp, "f", bcut))
            lp, lb = rtd_border_loops(ptmp), rtd_border_loops(btmp)
            last = (len(lb), len(lp), layers)
            rtd_log(u"  봉합 후보 %d겹: 기존 경계 %d / 패치 경계 %d" % (layers, len(lb), len(lp)))
            if len(lb) == len(lp) and lp:
                scale = math.sqrt(sum((bbox.max[i] - bbox.min[i]) ** 2 for i in range(3)))
                limit = max(scale * 0.012, 1e-4); available = set(range(len(lp))); valid = True
                for A in lb:
                    opts = []
                    for j in available:
                        B = lp[j]
                        ratio = min(rtd_loop_length(A), rtd_loop_length(B)) / max(rtd_loop_length(A), rtd_loop_length(B), 1e-12)
                        gap = rtd_loop_gap(A, B)
                        if ratio >= 0.5 and gap <= limit: opts.append((gap, j))
                    if not opts:
                        valid = False; break
                    _, j = min(opts); available.remove(j)
                if valid:
                    cmds.delete(btmp)
                    return base_region, ptmp, layers, bcut
            cmds.delete(ptmp, btmp)
        except Exception:
            for n in (ptmp, btmp):
                if cmds.objExists(n): cmds.delete(n)
            raise
    raise RuntimeError(u"얼굴 경계가 아직 맞지 않습니다 (기존 %s / 패치 %s, 확장 %s겹까지 검사). 선택 영역에 다른 메시 조각이 섞였거나 기존 메시가 원본과 크게 다릅니다." % (last or ("?", "?", "?")))

def rtd_centre(pl):
    n = float(len(pl)); return om.MPoint(sum(p.x for p in pl) / n, sum(p.y for p in pl) / n, sum(p.z for p in pl) / n)

def rtd_loop_length(loop):
    return sum(loop[i].distanceTo(loop[(i + 1) % len(loop)]) for i in range(len(loop)))

def rtd_loop_gap(a, b):
    # Symmetric nearest-point distance: refuse long bridges across facial features.
    return max(max(min(p.distanceTo(q) for q in b) for p in a),
               max(min(q.distanceTo(p) for p in a) for q in b))

def rtd_zip(A, B, fnS):
    def orient(L):
        c = rtd_centre(L); s = 0.0
        for i in range(len(L)):
            s += ((L[i] - c) ^ (L[(i + 1) % len(L)] - c)) * fnS.getClosestPointAndNormal(L[i], W_SPACE)[1]
        return s
    if (orient(A) > 0) != (orient(B) > 0):
        B = B[::-1]
    j0 = min(range(len(B)), key=lambda j: B[j].distanceTo(A[0]))
    B = B[j0:] + B[:j0]
    nA, nB = len(A), len(B); i = j = 0; tris = []
    while i < nA or j < nB:
        a0 = A[i % nA]; b0 = B[j % nB]
        if i >= nA or (j < nB and A[(i + 1) % nA].distanceTo(b0) >= a0.distanceTo(B[(j + 1) % nB])):
            t = (a0, B[(j + 1) % nB], b0); j += 1
        else:
            t = (a0, A[(i + 1) % nA], b0); i += 1
        nt = (t[1] - t[0]) ^ (t[2] - t[0])
        if nt.length() < 1e-12: continue
        if nt * fnS.getClosestPointAndNormal(rtd_centre(list(t)), W_SPACE)[1] < 0:
            t = (t[0], t[2], t[1])
        tris.append(t)
    return tris

def rtd_stitch(patch, base, fnS, in_region, bbox, name, cut_override=None):
    hole = cmds.ls(cmds.duplicate(base, name=name + "_body")[0], long=True)[0]
    cut = set(cut_override) if cut_override is not None else rtd_faces_where(hole, in_region, bbox)
    if not cut:
        raise RuntimeError(u"기존 메시에서 얼굴 영역을 찾지 못했습니다")
    kept = cmds.polyEvaluate(hole, face=True) - len(cut)
    cmds.delete(rtd_ranges(hole, "f", cut))
    LA = rtd_border_loops(hole); LB = rtd_border_loops(patch)
    if len(LA) != len(LB) or not LA:
        cmds.delete(hole)
        raise RuntimeError(u"봉합 경계 수가 맞지 않습니다 (기존 %d / 패치 %d). 잘못된 얼굴이 생성되지 않도록 중단했습니다. 영역과 메시를 확인하세요." % (len(LA), len(LB)))
    scale = math.sqrt(sum((bbox[3 + i] - bbox[i]) ** 2 for i in range(3)))
    max_gap = max(scale * 0.012, 1e-4)
    pairs = []; available = set(range(len(LB)))
    for A in LA:
        candidates = []
        for k in available:
            B = LB[k]
            ratio = min(rtd_loop_length(A), rtd_loop_length(B)) / max(rtd_loop_length(A), rtd_loop_length(B), 1e-12)
            gap = rtd_loop_gap(A, B)
            if ratio >= 0.5 and gap <= max_gap:
                candidates.append((gap, k))
        if not candidates:
            cmds.delete(hole)
            raise RuntimeError(u"패치와 기존 메시의 경계 고리가 맞지 않습니다. 최대 간격 제한 %.5fcm 또는 둘레 비율을 초과해 잘못된 면 생성을 중단했습니다. 얼굴 영역을 다시 등록하세요." % max_gap)
        _, k = min(candidates)
        available.remove(k); pairs.append((A, LB[k]))
    strips = []
    for A, B in pairs:
        for t in rtd_zip(A, B, fnS):
            strips.append(cmds.polyCreateFacet(p=[(q.x, q.y, q.z) for q in t], ch=False)[0])
    rtd_log(u"  기존 몸통 유지 %d면, 경계 고리 %d/%d, 이음매 삼각형 %d" % (kept, len(LA), len(LB), len(strips)))
    res = cmds.ls(cmds.polyUnite([hole, patch] + strips, ch=False, mergeUVSets=1, name=name)[0], long=True)[0]
    bb = cmds.exactWorldBoundingBox(res)
    cmds.polyMergeVertex(res, distance=1e-5 * math.sqrt((bb[3] - bb[0]) ** 2 + (bb[4] - bb[1]) ** 2 + (bb[5] - bb[2]) ** 2), ch=False)
    fr = om.MFnMesh(rtd_dag(res))
    tris = [f for f in range(fr.numPolygons) if fr.polygonVertexCount(f) == 3]
    if tris:
        cmds.polyQuad(rtd_ranges(res, "f", tris), angle=40, ch=False)
    cmds.polyNormal(res, normalMode=2, ch=False)
    rtd_fix_normals(res, fnS)
    return res

# ---------------- run ----------------
def rtd_prog(msg, pct, t0):
    if cmds.progressWindow(q=True, isCancelled=True):
        raise RuntimeError(u"사용자가 취소했습니다")
    cmds.progressWindow(e=True, progress=pct, status=msg)
    rtd_log(u"  [%5.1fs] %s" % (cmds.timerX(startTime=t0), msg))

def rtd_run(*a):
    ui = RTD["ui"]; dup = None; res = None; step = "start"
    t0 = cmds.timerX()
    cmds.undoInfo(openChunk=True, chunkName="Guided retopology")
    cmds.progressWindow(title=u"부위 지정 리토폴로지", progress=0, status=u"준비", isInterruptable=True)
    try:
        cmds.select(clear=True); cmds.selectMode(object=True)
        t, sh = rtd_target()
        g = lambda k: cmds.intFieldGrp(ui[k], q=True, value1=True)
        target, spacing, red, margin = g("faces"), max(1, g("spacing")), g("reduce"), max(2, g("margin"))
        eye_rings, pupil_rings, spokes = g("eye_rings"), g("pupil_rings"), max(4, g("spokes"))
        unif = cmds.floatSliderGrp(ui["unif"], q=True, value=True)
        sym = cmds.checkBox(ui["sym"], q=True, value=True)
        fsnap = cmds.checkBox(ui["fsnap"], q=True, value=True)
        face_only = cmds.checkBox(ui["face_only"], q=True, value=True)
        name = cmds.textFieldGrp(ui["name"], q=True, text=True).strip() or "retopo_guided"
        base = None; region = set()
        if face_only:
            base_text = cmds.textFieldButtonGrp(ui["base"], q=True, text=True).strip()
            if not base_text:
                base_text = rtd_default_base()
                if not base_text:
                    raise RuntimeError(u"유지할 기존 메시가 지정되지 않았습니다. 기존 리토폴로지 메시를 선택해 [선택으로 지정]을 누르세요.")
                cmds.textFieldButtonGrp(ui["base"], e=True, text=base_text)
                rtd_log(u"유지할 기존 메시 자동 지정: %s" % base_text)
            base, _ = rtd_mesh(base_text, u"유지할 기존 메시")
            region = rtd_set_ids("face")
            if not region:
                raise RuntimeError(u"'얼굴 전체 영역'을 먼저 등록하세요 (또는 '얼굴 영역만 교체'를 끄세요)")
        rtd_log(u"---- 실행: 목표 %d면(전체 기준), 얼굴만 교체 %s" % (target, face_only))

        step = "topology"; rtd_prog(u"원본 토폴로지 읽기 (처음 한 번만 오래 걸림)", 5, t0)
        fnS = om.MFnMesh(rtd_dag(sh)); T = rtd_topo(sh)
        bbS = cmds.exactWorldBoundingBox(t); tol = (bbS[4] - bbS[1]) * 0.01

        step = "duplicate"; rtd_prog(u"복사본 준비", 10, t0)
        dup = cmds.ls(cmds.duplicate(t, name=(name + "_patchTmp") if face_only else name)[0], long=True)[0]
        if cmds.objExists("working") and not dup.startswith("|working|"):
            dup = cmds.ls(cmds.parent(dup, "working")[0], long=True)[0]
        cmds.makeIdentity(dup, apply=True, translate=True, rotate=True, scale=True, normal=0)
        cmds.delete(dup, constructionHistory=True)
        cmds.polyNormalPerVertex(dup, unFreezeNormal=True)
        cmds.delete(dup, constructionHistory=True)

        step = "guides"; rtd_prog(u"가이드 계산", 20, t0)
        E = set()
        for key, label in RTD_EYES:
            try:
                e, info = rtd_eye_guides(T, fnS, dup, key, eye_rings, pupil_rings, spokes)
                if info is not None:
                    E |= e; rtd_log(u"  %s: %s" % (label, info or u"바깥 테두리만"))
            except Exception as ex:
                rtd_log(u"  %s 가이드 건너뜀: %s" % (label, ex))
        for key, label, _ in RTD_PARTS:
            try:
                e = rtd_part_guides(T, key, cmds.intField(ui["rings_" + key], q=True, value=True), spacing)
                if e:
                    E |= e; rtd_log(u"  %s 가이드 적용" % label)
            except Exception as ex:
                rtd_log(u"  %s 가이드 건너뜀: %s" % (label, ex))
        cmds.polySoftEdge(dup, angle=180, ch=False)
        if E:
            cmds.polySoftEdge(rtd_ranges(dup, "e", E), angle=0, ch=False)
        rtd_log(u"  가이드 엣지 %d개" % len(E))

        if face_only:
            step = "crop"; rtd_prog(u"얼굴 영역 + 여유 %d줄만 잘라내기" % margin, 30, t0)
            crop = set(rtd_layers(T, region, None, margin))
            cmds.delete(rtd_ranges(dup, "f", set(range(T["nf"])) - crop))
            # Compare world-space surface areas before closing the border: cap
            # polygons are temporary and must not inflate the density target.
            source_area = cmds.polyEvaluate(t, worldArea=True)
            crop_area = cmds.polyEvaluate(dup, worldArea=True)
            if source_area <= 0 or crop_area <= 0:
                raise RuntimeError(u"원본 또는 얼굴 영역의 월드 표면적이 0입니다.")
            nf0 = cmds.polyEvaluate(dup, face=True)
            rim = rtd_conv([dup + ".f[*]"], toEdge=True, border=True)
            cmds.polyCloseBorder(dup, ch=False)
            nf1 = cmds.polyEvaluate(dup, face=True)
            soft = rim + (rtd_conv(rtd_ranges(dup, "f", range(nf0, nf1)), fromFace=True, toEdge=True) if nf1 > nf0 else [])
            if soft:
                cmds.polySoftEdge(soft, angle=180, ch=False)
            cmds.polyTriangulate(dup, ch=False)
            # Area scaling alone can allocate only a few hundred faces to the
            # complete face at a 4k whole-body target, erasing eyes/nose/mouth.
            patch_target = max(1800, int(target * crop_area / source_area))
            rtd_log(u"  잘라낸 입력 %d면 -> 얼굴 패치 목표 %d면 (세부 묘사 최소값 포함)" % (cmds.polyEvaluate(dup, face=True), patch_target))
            rt_target = patch_target
        else:
            rt_target = target

        step = "pre-reduce"
        if red > 0:
            rtd_prog(u"사전 감소 %d%%" % red, 40, t0)
            try:
                cmds.polyReduce(dup, version=1, percentage=red, keepHardEdge=True, keepBorder=True, ch=False)
            except TypeError:
                cmds.polyReduce(dup, version=1, percentage=red, keepBorder=True, ch=False)

        step = "retopologize"; rtd_prog(u"리토폴로지 계산 (가장 오래 걸리는 단계)", 50, t0)
        # Do not preserve hundreds of guide edges on a small face crop: Maya
        # treats them as hard constraints and may greatly exceed target count.
        kw = dict(targetFaceCount=rt_target, faceUniformity=unif, preserveHardEdges=bool(E) and not face_only, ch=False)
        try:
            cmds.polyRetopo(dup, symmetry=sym, **kw)
        except Exception:
            if not sym: raise
            rtd_log(u"  대칭 실패 -> 대칭 없이 재실행"); cmds.polyRetopo(dup, **kw)

        actual_faces = cmds.polyEvaluate(dup, face=True)
        rtd_log(u"  리토폴로지 출력 %d면 / 목표 %d면" % (actual_faces, rt_target))
        if actual_faces > max(rt_target * 3, rt_target + 500):
            raise RuntimeError(u"리토폴로지 출력이 목표보다 너무 많습니다 (%d / %d면). 가이드 제약이나 입력 영역을 줄이거나 목표 면수를 높여 다시 시도하세요." % (actual_faces, rt_target))

        if face_only:
            step = "trim"; rtd_prog(u"얼굴 영역만 남기기", 70, t0)
            bb = om.MBoundingBox()
            for f in region:
                for v in T["fv"][f]:
                    bb.expand(fnS.getPoint(v, W_SPACE))
            pad = (bbS[4] - bbS[1]) * 0.03
            bb.expand(om.MPoint(bb.min.x - pad, bb.min.y - pad, bb.min.z - pad))
            bb.expand(om.MPoint(bb.max.x + pad, bb.max.y + pad, bb.max.z + pad))
            matched_region, matched_patch, grown, matched_cut = rtd_choose_region_patch(dup, base, fnS, T, region, bb)
            cmds.delete(dup); dup = matched_patch; region = matched_region
            rtd_log(u"  ?? ?? ??: ?? ???? ?? %d? ??" % grown)
            rpts = set()
            for f in region:
                rpts.update(T["fv"][f])
            src_pts = [fnS.getPoint(v, W_SPACE) for v in rpts]
        else:
            allp = fnS.getPoints(W_SPACE); src_pts = [allp[i] for i in range(0, len(allp), 2)]

        step = "snap"; rtd_prog(u"원본 표면에 붙이기", 78, t0)
        cmds.transferAttributes(sh, dup, transferPositions=1, transferNormals=0, transferUVs=0, transferColors=0, sampleSpace=0, searchMethod=3)
        cmds.delete(dup, constructionHistory=True)
        if fsnap:
            rtd_log(u"  튀어나온 부분 보정 %d개" % rtd_feature_snap(src_pts, dup, tol, fnS))
        rtd_fix_normals(dup, fnS)

        if face_only:
            step = "stitch"; rtd_prog(u"기존 메시에 이어 붙이기", 88, t0)
            bb = om.MBoundingBox()
            for p in src_pts:
                bb.expand(p)
            pad = (bbS[4] - bbS[1]) * 0.03
            bb.expand(om.MPoint(bb.min.x - pad, bb.min.y - pad, bb.min.z - pad)); bb.expand(om.MPoint(bb.max.x + pad, bb.max.y + pad, bb.max.z + pad))
            rtd_log(u"  새 얼굴 패치 %d면" % cmds.polyEvaluate(dup, face=True))
            res = rtd_stitch(dup, base, fnS, lambda c: fnS.getClosestPoint(c, W_SPACE)[1] in region, bb, name, cut_override=matched_cut)
            if cmds.objExists("working") and not res.startswith("|working|"):
                res = cmds.ls(cmds.parent(res, "working")[0], long=True)[0]
            dup = None
        else:
            res = dup; dup = None

        step = "finish"; rtd_prog(u"UV / 머티리얼", 95, t0)
        rtd_finish(res, sh)
        fd = om.MFnMesh(rtd_dag(res))
        sample = src_pts[::max(1, len(src_pts) // 4000)]
        ds = [p.distanceTo(fd.getClosestPoint(p, W_SPACE)[0]) for p in sample]
        cnt = {}
        for f in range(fd.numPolygons):
            k = min(fd.polygonVertexCount(f), 5); cnt[k] = cnt.get(k, 0) + 1
        border = cmds.ls(rtd_conv([res + ".f[*]"], toEdge=True, border=True), flatten=True)
        rtd_log(u"완료 (%.1fs): %s | %d면 (사각 %d, 삼각 %d, 다각 %d) | 열린 경계 %d | %s 형태 차이 평균 %.3f 최대 %.3f cm" % (
            cmds.timerX(startTime=t0), res.split("|")[-1], fd.numPolygons, cnt.get(4, 0), cnt.get(3, 0), cnt.get(5, 0), len(border),
            u"얼굴" if face_only else u"전체", sum(ds) / max(1, len(ds)), max(ds or [0])))
        if face_only and cmds.objExists(base):
            cmds.setAttr(base + ".visibility", 0)
        cmds.select(res, replace=True)
    except Exception as e:
        rtd_log(u"실패 (%s): %s" % (step, e))
        for n in (dup, res):
            if n and cmds.objExists(n):
                cmds.delete(n)
        cmds.warning(u"리토폴로지 실패: %s" % e)
    finally:
        cmds.progressWindow(endProgress=True)
        cmds.undoInfo(closeChunk=True)

def rtd_row(label, key, rings=None, pupil=False):
    if rings is not None:
        cmds.rowLayout(numberOfColumns=7, adjustableColumn=1)
    elif pupil:
        cmds.rowLayout(numberOfColumns=5, columnWidth5=(130, 70, 130, 50, 55), adjustableColumn=1)
    else:
        cmds.rowLayout(numberOfColumns=6, adjustableColumn=1)
    cmds.text(label=label, align="left")
    RTD["ui"]["cnt_" + key] = cmds.text(label=u"미지정", align="left")
    if rings is not None:
        RTD["ui"]["rings_" + key] = cmds.intField(value=rings, minValue=1, maxValue=6, width=45)
    if pupil:
        cmds.button(label=u"눈동자 중심 등록", command=lambda *a, k=key[:-6]: rtd_register_pupil(k))
    else:
        cmds.button(label=u"교체 등록", width=70, command=lambda *a, k=key: rtd_register(k))
        cmds.button(label=u"추가 등록", width=70, command=lambda *a, k=key: rtd_register(k, append=True))
    cmds.button(label=u"보기", command=lambda *a, k=key: rtd_show(k))
    cmds.button(label=u"지우기", command=lambda *a, k=key: rtd_clear(k))
    cmds.setParent("..")
    rtd_refresh(key)

step = "build dialog"
try:
    if cmds.window(RTD_WIN, exists=True):
        cmds.deleteUI(RTD_WIN)
    base_default = rtd_default_base()
    cmds.window(RTD_WIN, title=u"부위 지정 리토폴로지 v5 (추가 등록)", widthHeight=(650, 860), sizeable=True)
    cmds.scrollLayout(childResizable=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=5, columnOffset=("both", 8))
    cmds.frameLayout(label=u"대상과 선택 도구 (영역은 모두 대상 메시 위에서 선택)", marginWidth=6, marginHeight=4)
    RTD["ui"]["target"] = cmds.textFieldButtonGrp(label=u"대상(원본)", text="monkey_base", buttonLabel=u"선택으로 지정", columnWidth3=(80, 300, 100),
        buttonCommand=lambda *a: cmds.textFieldButtonGrp(RTD["ui"]["target"], e=True, text=(cmds.ls(sl=True, objectsOnly=True) or ["monkey_base"])[0]))
    cmds.frameLayout(label=u"바닐로피 참조 분석 (읽기 전용)", marginWidth=6, marginHeight=4)
    RTD["ui"]["reference"] = cmds.textFieldButtonGrp(label=u"참조 그룹", text="vanellope_reference", buttonLabel=u"선택", columnWidth3=(80, 300, 100),
        buttonCommand=lambda *a: cmds.textFieldButtonGrp(RTD["ui"]["reference"], e=True, text=(cmds.ls(sl=True, objectsOnly=True) or ["vanellope_reference"])[0]))
    cmds.button(label=u"눈·코·입·머리 곡면 및 메시 밀도 분석", command=rtd_analyze_reference, height=28)
    cmds.text(label=u"분석값은 가이드 배치 참고용입니다. 실제 영역은 monkey_base에서 등록하세요.", align="left")
    cmds.setParent("..")
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=2)
    cmds.button(label=u"면 + 올가미", command=lambda *a: rtd_tool("face"))
    cmds.button(label=u"사각형 여러 번 더하기", command=rtd_rect_start)
    cmds.button(label=u"정점 선택", command=lambda *a: rtd_tool("vertex"))
    cmds.setParent("..")
    cmds.rowLayout(numberOfColumns=5, adjustableColumn=2)
    cmds.text(label=u"최대 사각형 수")
    RTD["ui"]["rect_limit"] = cmds.intField(value=20, minValue=1, maxValue=100, width=55, changeCommand=lambda *_: rtd_rect_status())
    cmds.button(label=u"현재 사각형 추가", command=rtd_rect_add)
    cmds.button(label=u"누적 선택 보기", command=rtd_rect_show)
    cmds.button(label=u"누적 초기화", command=rtd_rect_clear)
    cmds.setParent("..")
    RTD["ui"]["rect_status"] = cmds.text(label=u"사각형 0 / 20 | 누적 0 면", align="left")
    cmds.text(label=u"시작 → 드래그 → 현재 사각형 추가 반복 → 부위의 추가 등록 또는 교체 등록", align="left")
    cmds.setParent("..")
    cmds.frameLayout(label=u"적용 범위", marginWidth=6, marginHeight=4)
    RTD["ui"]["face_only"] = cmds.checkBox(label=u"얼굴 영역만 교체 (나머지는 기존 토폴로지 그대로, 계산도 얼굴만)", value=True)
    RTD["ui"]["base"] = cmds.textFieldButtonGrp(label=u"유지할 기존 메시", text=base_default, buttonLabel=u"선택으로 지정", columnWidth3=(110, 270, 100),
        buttonCommand=lambda *a: cmds.textFieldButtonGrp(RTD["ui"]["base"], e=True, text=(cmds.ls(sl=True, objectsOnly=True) or [base_default])[0]))
    rtd_row(u"얼굴 전체 영역 (올가미)", "face")
    RTD["ui"]["margin"] = cmds.intFieldGrp(label=u"얼굴 바깥 여유 폭 (원본 면 줄)", value1=3, columnWidth2=(190, 80))
    cmds.setParent("..")
    for key, label in RTD_EYES:
        cmds.frameLayout(label=label + u"  (바깥 영역 > 눈알 > 눈동자 중심)", marginWidth=6, marginHeight=4)
        rtd_row(u"바깥 영역 (올가미)", key)
        rtd_row(u"눈알 / 눈 테두리 (올가미)", key + "_ball")
        rtd_row(u"눈동자 중심 (정점 1개)", key + "_pupil", pupil=True)
        cmds.setParent("..")
    cmds.frameLayout(label=u"기타 부위 (숫자 = 바깥으로 만들 고리 수)", marginWidth=6, marginHeight=4)
    for key, label, rings in RTD_PARTS:
        rtd_row(label, key, rings=rings)
    cmds.setParent("..")
    cmds.frameLayout(label=u"옵션", marginWidth=6, marginHeight=4)
    RTD["ui"]["faces"] = cmds.intFieldGrp(label=u"목표 면 수 (몸 전체 기준 밀도)", value1=4000, columnWidth2=(190, 80))
    RTD["ui"]["unif"] = cmds.floatSliderGrp(label=u"면 균일도 (0=곡률 따라감)", field=True, minValue=0.0, maxValue=1.0, value=0.2, columnWidth3=(190, 60, 180))
    RTD["ui"]["eye_rings"] = cmds.intFieldGrp(label=u"눈 테두리~바깥 고리 수", value1=3, columnWidth2=(190, 80))
    RTD["ui"]["pupil_rings"] = cmds.intFieldGrp(label=u"눈동자 둘레 고리 수", value1=2, columnWidth2=(190, 80))
    RTD["ui"]["spokes"] = cmds.intFieldGrp(label=u"눈동자 방사선 수", value1=8, columnWidth2=(190, 80))
    RTD["ui"]["spacing"] = cmds.intFieldGrp(label=u"기타 부위 고리 간격 (면 줄)", value1=3, columnWidth2=(190, 80))
    RTD["ui"]["reduce"] = cmds.intFieldGrp(label=u"사전 감소 % (얼굴만 교체 시 0 권장)", value1=0, columnWidth2=(190, 80))
    RTD["ui"]["sym"] = cmds.checkBox(label=u"좌우 대칭 (실패하면 자동으로 끄고 진행)", value=False)
    RTD["ui"]["fsnap"] = cmds.checkBox(label=u"튀어나온 부분 보정", value=True)
    RTD["ui"]["name"] = cmds.textFieldGrp(label=u"결과 이름", text="monkey_retopo_face", columnWidth2=(190, 200))
    cmds.setParent("..")
    cmds.button(label=u"리토폴로지 실행  (진행 창에서 Esc = 취소)", height=36, backgroundColor=(0.30, 0.45, 0.30), command=rtd_run)
    RTD["ui"]["log"] = cmds.scrollField(editable=False, wordWrap=True, height=190, text="")
    cmds.showWindow(RTD_WIN)
    print("Guided retopology dialog v4 opened. Keep-mesh default: %s" % (base_default or "none"))
except Exception as exc:
    print("FAILED at step %r: %s" % (step, exc))
    raise
