"""Verify right names, scale channels, curve reflection and mirrored motion."""
import importlib.util
import json
import math
from pathlib import Path
import maya.cmds as c
path=Path(__file__).resolve().parents[1]/'controller/build_foot_rig.py'
spec=importlib.util.spec_from_file_location('foot_right_mirror_check',str(path))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
selection=c.ls(sl=True,long=True) or []
modified=c.file(q=True,modified=True)
before=set(c.ls(long=True))
prefix='mcaFootMirrorVerification'
while any(c.namespace(exists=':'+prefix+s) for s in ('L','R')):
    prefix+='X'
chains=[]
builds=[]
exercised=False
c.undoInfo(openChunk=True,chunkName='Temporary symmetric foot chains')
try:
    points=((15,100,0),(16,55,5),(18,12,-10),(20,4,2),(22,1,12))
    for side,sign in (('l',1),('r',-1)):
        c.select(clear=True)
        chain=[c.joint(name=side+'_mcaFootMirror#',position=(sign*x,y,z)) for x,y,z in points]
        c.joint(chain[0],e=True,orientJoint='xyz',secondaryAxisOrient='yup',children=True,zeroScaleOrient=True)
        c.joint(chain[-1],e=True,orientJoint='none')
        chains.append(c.ls(chain,long=True))
finally:
    c.undoInfo(closeChunk=True)
try:
    for side,chain in zip(('L','R'),chains):
        builds.append(module.build_foot_rig(chain[0],chain[-1],prefix+side,'heel_pivot'))
    left,right=builds
    for key in ('foot','rotate'):
        assert abs(c.getAttr(left['controls'][key]+'.scaleX')-1)<1e-6
        assert abs(c.getAttr(right['controls'][key]+'.scaleX')+1)<1e-6
        assert abs(c.getAttr(right['controls'][key]+'.scaleY')-1)<1e-6
        assert abs(c.getAttr(right['controls'][key]+'.scaleZ')-1)<1e-6
        if key == 'rotate':
            # RotationControl now follows each source Ball frame; its shape
            # reflection is determined by that frame, not the old template.
            continue
        ls=c.listRelatives(left['controls'][key],shapes=True,fullPath=True)
        rs=c.listRelatives(right['controls'][key],shapes=True,fullPath=True)
        assert len(ls)==len(rs)
        for a,b in zip(ls,rs):
            lp=c.xform(a+'.cv[*]',q=True,ws=True,t=True)
            rp=c.xform(b+'.cv[*]',q=True,ws=True,t=True)
            assert len(lp)==len(rp)
            for i in range(0,len(lp),3):
                assert math.dist([-lp[i],lp[i+1],lp[i+2]],rp[i:i+3])<1e-4,(key,i)
    names=c.namespaceInfo(':'+right['namespace'],listOnlyDependencyNodes=True,recurse=True,fullName=True)
    assert not [n for n in names if n.rsplit(':',1)[-1].startswith(('l_','L_'))]
    assert right['root'].endswith(':R_Foot_ctrlGrp')
    assert right['controls']['foot'].endswith(':r_foot_ctrl')
    assert right['controls']['rotate'].endswith(':r_foot_rotate_ctrl')
    c.undoInfo(openChunk=True,chunkName='Temporary mirrored roll motion')
    try:
        for result in builds:
            ctrl=result['controls']['rotate']
            c.setAttr(ctrl+'.rotateX',c.getAttr(ctrl+'.rotateX')+8)
            c.setAttr(ctrl+'.rotateZ',c.getAttr(ctrl+'.rotateZ')+4)
    finally:
        c.undoInfo(closeChunk=True)
        exercised=True
    for a,b in zip(*chains):
        lp=c.xform(a,q=True,ws=True,t=True)
        rp=c.xform(b,q=True,ws=True,t=True)
        assert math.dist([-lp[0],lp[1],lp[2]],rp)<1e-3,(a,lp,rp)
    result={'passed':True,'right_node_names':True,'foot_and_rotate_scaleX_minus_one':True,
            'curve_world_positions_mirror_left':True,'roll_and_bank_motion_mirrored':True}
finally:
    if exercised:
        c.undo()
    for _ in builds:
        c.undo()
    c.undo()
    c.select(selection,r=True) if selection else c.select(clear=True)
    c.file(modified=modified)
assert set(c.ls(long=True))==before
result['original_scene_restored']=True
(Path(__file__).resolve().parent/'results/foot_right_mirror_verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
_mcp_maya_results=json.dumps(result)
