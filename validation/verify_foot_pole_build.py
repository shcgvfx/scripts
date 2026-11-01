"""Build on copies of caller-specified real chains, then undo all edits."""
import importlib.util
import json
import math
from pathlib import Path
import maya.cmds as c
path=Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec=importlib.util.spec_from_file_location('foot_pole_build_check',str(path))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
selection=c.ls(sl=True,long=True) or []
modified=c.file(q=True,modified=True)
before_nodes=set(c.ls(long=True))
reports=[]
try:
    for index in range(0,len(ARGUMENTS),2):
        hip,toe=ARGUMENTS[index:index+2]
        original=module._chain(hip,toe)
        namespace='mcaFootPoleBuildVerification'
        while c.namespace(exists=':'+namespace):
            namespace+='X'
        built=False
        c.undoInfo(openChunk=True,chunkName='Temporary real foot chain copy')
        try:
            source_name=original[0].rsplit('|',1)[-1].rsplit(':',1)[-1]
            prefix='r_' if source_name.lower().startswith('r_') else 'l_'
            root=c.duplicate(original[0],name=prefix+'mcaFootPoleFixture#',renameChildren=True)[0]
            chain=[c.ls(root,long=True)[0]]
            for _ in range(4):
                children=c.listRelatives(chain[-1],children=True,fullPath=True,type='joint')
                assert len(children)==1
                chain.append(children[0])
        finally:
            c.undoInfo(closeChunk=True)
        try:
            result=module.build_foot_rig(chain[0],chain[-1],namespace,'heel_pivot')
            built=True
            is_right=prefix=='r_'
            for key in ('foot','rotate'):
                sx=c.getAttr(result['controls'][key]+'.scaleX')
                assert abs(sx-(-1 if is_right else 1))<1e-6,(key,sx)
            if is_right:
                names=c.namespaceInfo(':'+namespace,listOnlyDependencyNodes=True,recurse=True,fullName=True) or []
                assert not [n for n in names if n.rsplit(':',1)[-1].startswith(('l_','L_'))]
            points=[c.xform(n,q=True,ws=True,t=True) for n in chain]
            control=result['controls']['pole']
            actual=c.xform(control,q=True,ws=True,t=True)
            expected=module.pole_position(points,prefix=='r_')
            assert math.dist(actual,expected)<1e-5
            leg=math.dist(points[0],points[1])+math.dist(points[1],points[2])
            ratio=math.dist(actual,points[1])/leg
            assert .05<ratio<.4,ratio
            # Move to a deliberately sideways location, preserving the pose,
            # then verify that repair returns it forward with full pose intact.
            c.undoInfo(openChunk=True,chunkName='Temporary PV repair exercise')
            try:
                h,k,a=[module.om.MVector(p) for p in points[:3]]
                axis=(a-h).normal()
                sideways=(module.om.MVector(actual)-k)^axis
                target=list(k+sideways.normal()*leg)
                group=result['pole_group']
                gp=c.xform(group,q=True,ws=True,t=True)
                c.xform(group,ws=True,t=[gp[i]+target[i]-actual[i] for i in range(3)])
                module._match_knee_twist(result['handles'][0],chain,points)
                matrices={n:c.xform(n,q=True,ws=True,m=True) for n in chain}
                repair=module.reposition_foot_pole(chain[0],chain[-1],control,group,result['handles'][0],manage_undo=False)
                for n,matrix in matrices.items():
                    assert max(abs(a-b) for a,b in zip(matrix,c.xform(n,q=True,ws=True,m=True)))<1e-4,n
            finally:
                c.undoInfo(closeChunk=True)
                c.undo()
            reports.append({'source':hip,'pole_position':actual,'knee_distance_to_leg_length_ratio':ratio,
                            'build_passed':True,'repair_preserves_joint_matrices':True})
        finally:
            if built:
                c.undo()
            c.undo()
finally:
    c.select(selection,r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
assert set(c.ls(long=True))==before_nodes
result={'passed':True,'reports':reports,'original_scene_restored':True}
(Path(__file__).resolve().parent/'results/foot_pole_build_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results=json.dumps(result)
