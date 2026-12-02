# 성능 측정

## 실행 방법

성능 벤치마크는 사용자 씬을 건드리지 않도록 Maya 2027 `mayapy` batch 프로세스에서만 실행됩니다. 100/500/1,000 joint disposable scene을 만들고, 다음 읽기 작업을 각각 3회 측정해 중앙값/최솟값/최댓값을 JSON으로 기록합니다.

- 선택 계층에서 joint 수집
- 전체 Rig Validator
- Joint Rest Snapshot capture
- Outliner 분류형 Scene Snapshot capture

PowerShell:

```powershell
& "C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe" -m maya_rig_toolkit.tests.maya_performance_benchmarks `
  --counts 100 500 1000 --repeats 3 `
  --output validation/results/maya_performance.json
```

이 모듈은 batch 여부, 현재 scene 파일 경로, 수정 여부를 먼저 확인합니다. 파일이 열려 있거나 dirty 상태면 `cmds.file(new=True)` 전에 중단하며, Maya 대화형 세션에서도 중단합니다. dirty batch scene 거부는 Maya integration 회귀 테스트로 확인합니다. 결과는 성능 추세 기록용이며 장비별 차이가 있어 pass/fail 시간 기준은 두지 않습니다.

## 측정 결과

2026-11-23에 Windows 11, Maya 2027, Python 3.13.9에서 측정했습니다. 각 값은 세 번 실행한 중앙값이며, 시간 단위는 초입니다.

| Joint 수 | 선택 계층 수집 | Rig Validator | Rest Snapshot | 분류형 Scene Snapshot |
|---:|---:|---:|---:|---:|
| 100 | 0.000153 | 0.056941 | 0.130789 | 0.656698 |
| 500 | 0.001455 | 0.293126 | 0.651650 | 3.339884 |
| 1,000 | 0.002714 | 0.572806 | 1.384733 | 6.775314 |

측정한 네 작업은 이 fixture 범위에서 joint 수에 대체로 비례해 늘었습니다. 1,000-joint 분류형 snapshot은 약 6.78초였습니다. 실제 Outliner 범위에 constraint, controller, skinCluster, utility node, geometry가 함께 있으면 시간이 달라질 수 있습니다. 이 표는 현재 machine의 batch 측정이지, 다른 장비나 interactive Maya의 보장 성능은 아닙니다.

전체 raw 결과: [`maya_performance_20261123_1522.json`](../../validation/results/maya_performance_20261123_1522.json).

## 범위 및 제한

- 측정 중 artist scene을 열거나 수정하지 않았습니다. 각 크기마다 새 disposable batch scene을 사용했습니다.
- benchmark는 clean unnamed batch scene에서 시작해야 합니다. scene path가 있거나 `modified=True`이면 초기화하지 않고 거부합니다.
- 이 benchmark는 평가/읽기 작업만 포함합니다. Control/IK/FK build 비용, animation evaluation, viewport refresh, Undo history, production scene save 비용은 측정하지 않습니다.
- Maya GUI 창과 `MQtUtil.mainWindow()` parent 연결은 성능 벤치마크 범위가 아닙니다.
