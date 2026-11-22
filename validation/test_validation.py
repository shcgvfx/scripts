"""Integration smoke test. Run with Maya 2024 or 2027 mayapy; creates only temporary scenes."""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile


def main():
    import maya.standalone
    maya.standalone.initialize(name='python')
    import maya.cmds as c
    with tempfile.TemporaryDirectory(prefix='maya_validation_') as folder:
        root=pathlib.Path(folder)
        scene=root/'fixture.ma'
        c.file(new=True,force=True)
        c.namespace(add='asset')
        mesh=c.polyCube(name='asset:arbitrary_mesh')[0]
        c.select(clear=True)
        j=c.joint(name='asset:arbitrary_joint')
        c.skinCluster(j,mesh,toSelectedBones=True)
        zero=c.createNode('transform',name='zero_scale');c.setAttr(zero+'.scaleX',0)
        for parent in ('groupA','groupB'):
            c.createNode('transform',name=parent)
            c.createNode('transform',name='same_name',parent=parent)
        tex=c.shadingNode('file',asTexture=True)
        c.setAttr(tex+'.fileTextureName',str(root/'missing.png'),type='string')
        # Explicit curve avoids user animation preferences changing fixture creation.
        curve=c.createNode('animCurveTL',name='fixture_curve')
        animated=c.createNode('transform',name='animated_target')
        c.connectAttr(curve+'.output',animated+'.translateX')
        import maya.api.OpenMaya as om
        import maya.api.OpenMayaAnim as oma
        selection=om.MSelectionList();selection.add(curve)
        fn=oma.MFnAnimCurve(selection.getDependNode(0))
        fn.addKey(om.MTime(1,om.MTime.uiUnit()),0)
        fn.addKey(om.MTime(10000,om.MTime.uiUnit()),1)
        c.playbackOptions(minTime=1,maxTime=24)
        c.file(rename=str(scene));c.file(save=True,type='mayaAscii')
        assert 'createNode animCurve' in scene.read_text(encoding='utf-8',errors='replace'), 'Fixture animation was not saved: '+str(c.ls(type='animCurve'))
        before=hashlib.sha256(scene.read_bytes()).hexdigest()
        runner=pathlib.Path(__file__).with_name('validate_scene.py')
        result=subprocess.run([sys.executable,str(runner),str(scene),'--output-dir',str(root/'results')],capture_output=True)
        reports=list((root/'results').glob('*.json'))
        assert len(reports)==1, result.stdout[-3000:]+result.stderr[-3000:]
        report=json.loads(reports[0].read_text(encoding='utf-8'))
        findings=report['findings']
        assert len(report['checks'])==6,report
        assert not [x for x in findings if x['status'] in ('error','unavailable')],report
        assert any(x['message']=='External path missing or unresolved' for x in findings)
        assert any(x['message']=='Zero or near-zero scale' for x in findings)
        assert any(x['message']=='Duplicate short DAG names' and x['duplicates'] for x in findings)
        assert any(x['area']=='skin' and x['status']=='pass' and x['vertices']==8 for x in findings)
        assert any(x.get('keys_outside_playback')==[10000.0] for x in findings), [x for x in findings if x['area']=='animation']
        assert report['sha256_before']==report['sha256_after']==before
        assert hashlib.sha256(scene.read_bytes()).hexdigest()==before
        bad=subprocess.run([sys.executable,str(runner),str(root/'missing.ma'),'--output-dir',str(root/'invalid')],capture_output=True)
        invalid=json.loads(next((root/'invalid').glob('*.json')).read_text(encoding='utf-8'))
        assert invalid['result']=='error' and not invalid['checks']
        print('PASS: namespace mesh/skin, missing dependency, zero scale, duplicate names, out-of-range keys, immutable source, missing input report')
    maya.standalone.uninitialize()


if __name__=='__main__':
    main()
