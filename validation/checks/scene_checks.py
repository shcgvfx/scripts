import collections
import glob
import math
import os
import pathlib
import re


def inventory(ctx):
    c, f = ctx['cmds'], ctx['finding']
    counts = collections.Counter(c.nodeType(n) for n in c.ls(long=True))
    f('inventory', 'info', 'Node counts by type', counts=dict(counts), units={k: c.currentUnit(q=True, **{k: True}) for k in ('linear', 'angle', 'time')})
    unknown = sorted(set(sum((c.ls(type=t, long=True) or [] for t in ('unknown', 'unknownDag', 'unknownTransform')), [])))
    f('inventory', 'unavailable' if unknown else 'pass', 'Unknown nodes limit validation' if unknown else 'No unknown nodes', nodes=unknown)
    scripts = c.ls(type='script') or []
    f('inventory', 'info', 'Script nodes present; execution disabled at load', nodes=scripts)


def dependencies(ctx):
    c, f, base = ctx['cmds'], ctx['finding'], ctx['base']
    def inspect(node, attr, raw):
        if not raw:
            f('dependencies', 'warning', 'Empty external path', node=node, attribute=attr); return
        expanded = os.path.expandvars(os.path.expanduser(raw))
        p = pathlib.Path(expanded)
        if not p.is_absolute(): p = base / p
        pattern = re.sub(r'<(?:UDIM|UVTILE)>', '*', str(p), flags=re.I)
        pattern = re.sub(r'<f\d*>|#+|%0?\d*d', '*', pattern, flags=re.I)
        found = bool(glob.glob(pattern)) if pattern != str(p) else p.exists()
        f('dependencies', 'pass' if found else 'warning', 'External path found' if found else 'External path missing or unresolved', node=node, attribute=attr, path=raw, resolved=str(p), tokenized=pattern != str(p))
    for ref in c.ls(type='reference') or []:
        if ref == 'sharedReferenceNode': continue
        try:
            raw = c.referenceQuery(ref, filename=True, withoutCopyNumber=True)
            inspect(ref, 'reference', raw)
            if not c.referenceQuery(ref, isLoaded=True):
                f('dependencies', 'skipped', 'Unloaded reference contents not inspected', node=ref)
        except RuntimeError as exc:
            f('dependencies', 'unavailable', 'Reference query failed', node=ref, detail=str(exc))
    attributes = {'file': ['fileTextureName'], 'aiImage': ['filename'], 'AlembicNode': ['abc_File'], 'gpuCache': ['cacheFileName'], 'audio': ['filename']}
    for typ, attrs in attributes.items():
        if typ not in (c.allNodeTypes() or []): continue
        for node in c.ls(type=typ) or []:
            for attr in attrs:
                if c.attributeQuery(attr, node=node, exists=True): inspect(node, attr, c.getAttr(node+'.'+attr))
    for node in c.ls(type='cacheFile') or []:
        folder, name = c.getAttr(node+'.cachePath'), c.getAttr(node+'.cacheName')
        inspect(node, 'cachePath/cacheName', os.path.join(folder or '', (name or '')+'.xml'))


def transforms(ctx):
    c, f = ctx['cmds'], ctx['finding']
    names = collections.defaultdict(list)
    for node in c.ls(dag=True, long=True) or []: names[node.rsplit('|', 1)[-1]].append(node)
    duplicates = {k: v for k, v in names.items() if len(v)>1}
    f('transforms', 'warning' if duplicates else 'pass', 'Duplicate short DAG names' if duplicates else 'Unique short DAG names', duplicates=duplicates)
    for node in c.ls(type='transform', long=True) or []:
        values = {a: c.getAttr(node+'.'+a)[0] for a in ('translate', 'rotate', 'scale')}
        if any(not math.isfinite(v) for vals in values.values() for v in vals):
            f('transforms', 'error', 'Non-finite transform values', node=node, values=str(values))
        if any(abs(v)<1e-12 for v in values['scale']):
            f('transforms', 'warning', 'Zero or near-zero scale', node=node, scale=values['scale'])
        elif any(v<0 for v in values['scale']):
            f('transforms', 'warning', 'Negative scale; check whether intentional', node=node, scale=values['scale'])


def meshes(ctx):
    c, om, f = ctx['cmds'], ctx['om'], ctx['finding']
    for node in c.ls(type='mesh', long=True, noIntermediate=True) or []:
      try:
        sel=om.MSelectionList(); sel.add(node); dag=sel.getDagPath(0); mesh=om.MFnMesh(dag)
        f('meshes', 'info', 'Mesh topology counts', node=node, vertices=mesh.numVertices, edges=mesh.numEdges, faces=mesh.numPolygons)
        for flag in ('nonManifoldEdges', 'nonManifoldVertices', 'laminaFaces', 'invalidEdges', 'invalidVertices'):
            result=c.polyInfo(node, **{flag: True}) or []
            f('meshes', 'warning' if result else 'pass', flag, node=node, components=result)
        bad_points=[i for i,p in enumerate(mesh.getPoints()) if not all(math.isfinite(v) for v in (p.x,p.y,p.z))]
        if bad_points: f('meshes','error','Non-finite vertices',node=node,vertices=bad_points)
        it=om.MItMeshPolygon(dag); degenerate=[]
        while not it.isDone():
            if it.getArea(om.MSpace.kObject)<=1e-12: degenerate.append(it.index())
            it.next()
        f('meshes','warning' if degenerate else 'pass','Zero or near-zero area faces (object space)',node=node,faces=degenerate)
        shaders, indices=mesh.getConnectedShaders(dag.instanceNumber())
        missing=[i for i,x in enumerate(indices) if x<0]
        f('materials','warning' if missing else 'pass','Face material assignments',node=node,unassigned_faces=missing,shading_groups=[om.MFnDependencyNode(s).name() for s in shaders])
      except Exception as exc:
        f('meshes','unavailable','Mesh check failed',node=node,detail=str(exc))


def rig(ctx):
    c, om, f = ctx['cmds'], ctx['om'], ctx['finding']
    import maya.api.OpenMayaAnim as oma
    f('rig','info','Rig inventory',joints=c.ls(type='joint',long=True) or [],ik_handles=c.ls(type='ikHandle',long=True) or [])
    for node in c.ls(type='constraint') or []:
        targets=c.listConnections(node+'.target',source=True,destination=False) or []
        outputs=c.listConnections(node,source=False,destination=True,plugs=True) or []
        f('rig','pass' if targets and outputs else 'warning','Constraint connections',node=node,targets=sorted(set(targets)),outputs=sorted(set(outputs)))
    for node in c.ls(type='skinCluster') or []:
      try:
        s=om.MSelectionList();s.add(node);skin=oma.MFnSkinCluster(s.getDependNode(0))
        influences=[p.fullPathName() for p in skin.influenceObjects()]
        for output in skin.getOutputGeometry():
            if not output.hasFn(om.MFn.kMesh):
                f('skin','skipped','Non-polygon skin output',node=node);continue
            dag=om.MDagPath.getAPathTo(output); count=om.MFnMesh(dag).numVertices
            issues=collections.defaultdict(list); blended=0
            for start in range(0,count,2048):
                ids=list(range(start,min(start+2048,count)))
                comp=om.MFnSingleIndexedComponent();obj=comp.create(om.MFn.kMeshVertComponent);comp.addElements(ids)
                weights,n=skin.getWeights(dag,obj)
                for offset,vid in enumerate(ids):
                    row=weights[offset*n:(offset+1)*n]
                    if any(not math.isfinite(w) or w<0 for w in row): issues['invalid'].append(vid);continue
                    total=sum(row)
                    if total<1e-8: issues['unweighted'].append(vid)
                    elif abs(total-1)>1e-5: issues['non_normalized'].append(vid)
                    if sum(w>1e-5 for w in row)>1: blended+=1
            mode=c.getAttr(node+'.normalizeWeights')
            status='error' if issues['invalid'] or issues['unweighted'] else 'warning' if issues['non_normalized'] else 'pass'
            f('skin',status,'Skin weight inspection; normalization mode affects interpretation of stored sums',node=node,mesh=dag.fullPathName(),influences=influences,vertices=count,normalization_mode=mode,blended_vertices=blended,issues=dict(issues))
      except Exception as exc:
        f('skin','unavailable','Skin check failed',node=node,detail=str(exc))


def animation(ctx):
    c,f=ctx['cmds'],ctx['finding']
    start,end=c.playbackOptions(q=True,minTime=True),c.playbackOptions(q=True,maxTime=True)
    f('animation','info','Runtime playback range (script-node saved settings may be absent)',start=start,end=end,current=c.currentTime(q=True))
    curves=c.ls(type='animCurve') or []
    for node in curves:
        unitless=c.nodeType(node).startswith('animCurveU')
        keys=c.keyframe(node,q=True,**({'floatChange':True} if unitless else {'timeChange':True})) or []
        outputs=c.listConnections(node,source=False,destination=True,plugs=True) or []
        outside=[] if unitless else [t for t in keys if t<start or t>end]
        f('animation','warning' if not outputs or outside else 'info','Animation curve inventory',node=node,input_kind='unitless' if unitless else 'time',key_count=len(keys),input_range=[min(keys),max(keys)] if keys else None,keys_outside_playback=outside,outputs=outputs)
    f('animation','info','Animation curve count',count=len(curves))


CHECKS=[('inventory',inventory),('dependencies',dependencies),('transforms',transforms),('meshes',meshes),('rig',rig),('animation',animation)]
