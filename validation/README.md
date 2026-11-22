# Maya 2024/2027 씬 검증

Maya 2024 또는 2027의 해당 `mayapy.exe`로 실행하는 `.ma` 파일 정적 검사 도구입니다.
현재 열려 있는 Maya에 연결하지 않으며, 입력 파일을 저장하거나 자동 수정하지 않습니다.

```powershell
& 'C:\Program Files\Autodesk\Maya2027\bin\mayapy.exe' .\validation\validate_scene.py 'D:\project\scenes\asset.ma' --project 'D:\project'
# Maya 2024에서도 해당 설치 경로의 mayapy.exe를 사용합니다.
```

`--project`는 선택 사항입니다. 생략하면 씬 상위 폴더에서 `workspace.mel`을 찾습니다.
찾지 못하면 씬 폴더를 상대 경로 기준으로 사용하고 경고를 남깁니다.
프로젝트 기준이 잘못되면 외부 파일 누락 판정도 달라질 수 있습니다.
`--output-dir`로 결과 폴더를 지정할 수 있습니다. 기본값은 이 폴더의 `results/`입니다.
일반 Python에서 직접 검사하거나 Maya Script Editor에서 실행하는 도구가 아닙니다.

## 검사와 결과

- 파일 읽기, 요구 플러그인, Maya 로딩 오류·경고, 알 수 없는 노드.
- 레퍼런스, file/aiImage 텍스처, Alembic, GPU 캐시, cacheFile XML, 오디오 경로.
- 노드·단위 현황, 중복 짧은 DAG 이름, 비정상 트랜스폼 수치, 0·음수 스케일.
- 출력 메시별 개수, 비다양체 구조, 라미나 면, 고립 요소, 비정상 좌표, 퇴화 면.
- 메시 면의 shading group 할당 상태.
- 조인트·IK 현황, 제약 입력·출력 연결, 폴리곤 스킨의 가중치 상태.
- 재생 범위, 시간 기반/단위 없는 애니메이션 커브, 키 범위와 출력 연결.

JSON에 노드 경로와 문제 컴포넌트 번호, 로딩 메시지, 상세 결과를 기록합니다.
Markdown은 요약용입니다. `pass`는 해당 검사 기준 충족, `info`는 현황,
`warning`은 검토 대상, `error`는 명확한 데이터 문제나 실행 실패,
`unavailable`은 검사 불가, `skipped`는 의도적인 미실행입니다.
음수 스케일·중복 이름·범위 밖 키는 의도된 상태일 수 있습니다.
혼합 가중치는 개수만 기록하며 오류로 판정하지 않습니다.
스킨 합계 경고는 저장된 가중치를 기준으로 하며 normalizeWeights 모드도 함께 기록합니다.

전체 결과는 error → incomplete → review → pass 우선순위입니다.
error/incomplete일 때 0이 아닌 코드로 종료하며 그 외에는 0입니다. 0도 경고가 있을 수 있습니다.
코드에서는 2를 요청하지만 Windows mayapy가 실제 종료 코드를 1로 바꿀 수 있어 상세 판정은 JSON의 result를 사용합니다.
결과 파일 이름에는 시각과 고유 ID를 포함하며 기존 보고서를 덮어쓰지 않습니다.
입력 파일 SHA-256을 검사 전후 비교합니다.

## 한계

스크립트 노드 실행은 비활성화합니다. 이에 의존하는 초기화는 검증에 반영되지 않습니다.
Maya ASCII 자체는 Maya 명령을 포함하므로 이 도구는 신뢰할 수 없는 파일을 위한 보안 샌드박스가 아닙니다.
씬은 로딩 후 현재 프레임에서 검사합니다. 모션·충돌·집게 닫힘·축의 의도·렌더 품질은 판정하지 않습니다.
스크립트 노드에 저장된 재생 범위·현재 프레임은 복원되지 않을 수 있습니다.
보고서의 재생 범위·검사 프레임은 파일 로딩 후 실제 런타임 값을 사용합니다.
회전 검증은 아직 구현하지 않았으며 보고서에 skipped로 남깁니다.
커스텀 플러그인의 모든 외부 파일 속성, 이미지 시퀀스/UDIM의 모든 타일,
cacheFile의 실제 데이터 조각까지 검사하지 않습니다. 경로 패턴은 하나 이상의 일치 파일만 확인합니다.
언로드된 레퍼런스 내부와 알 수 없는 노드의 기능은 검증할 수 없습니다.
현재 프레임의 검사 결과를 모든 프레임의 정상 동작 보장으로 해석하면 안 됩니다.

검사 확장은 `checks/scene_checks.py`의 `CHECKS` 목록에 함수를 등록합니다.
검사 코드는 씬을 변경하지 않고 `finding(area, status, message, **details)`로 결과를 기록해야 합니다.

통합 테스트: Maya 2024 또는 2027 `mayapy.exe validation/test_validation.py`.
임시 씬으로 네임스페이스 메시·스킨, 누락 텍스처, 0 스케일, 중복 이름,
범위 밖 키 탐지와 원본 보존, 존재하지 않는 입력의 오류 보고서를 확인합니다.

## 기준 문서

- [Maya 2024 Python commands](https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/index.html)
- [Maya 2027 Python commands](https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/index.html)
- [Maya 2024 Python API 2.0](https://help.autodesk.com/cloudhelp/2024/ENU/MAYA-API-REF/py_ref/index.html)
- [Maya 2027 Python API 2.0](https://help.autodesk.com/cloudhelp/2027/ENU/MAYA-API-REF/py_ref/index.html)
