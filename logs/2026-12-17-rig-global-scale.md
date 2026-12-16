# 캐릭터 리그 스케일 수정 기록

## 증상과 원인

- `CHARACTER_RIG_GRP`를 균일하게 확대하면 척추와 몸통 메시가 과도하게 늘어났다.
- `Spine_Spline_CRV`와 `nezuk_body_low_GEO`는 부모 변형과 스킨 조인트 변형을 모두 받아 스케일이 중복 적용됐다.
- 스케일 2에서 척추 커브 첫 CV와 골반 조인트의 월드 Y가 약 10.3에서 41.2로 이동했고, 몸통 메시 X 범위가 약 ±5.86에서 ±23.44로 확대됐다.

## Maya 씬 변경

아래 두 트랜스폼의 `inheritsTransform`을 `True`에서 `False`로 변경했다.

- `|CHARACTER_RIG_GRP|CONTROLS_GRP|BASE_CONTROL_GRP|Spine_Spline_IK_grp|Spine_Spline_CRV`
- `|CHARACTER_RIG_GRP|GEOMETRY_GRP|nezuk_GRP|nezuk_body_GRP|nezuk_body_low_GEO`

이는 부모의 이동과 회전 상속에도 영향을 주므로, 스킨 및 컨트롤러 동작을 함께 검증해야 한다. 씬 자체는 이 저장소에 포함되지 않는다.

## 검증

- 현재 기본 포즈에서 스케일 0.5와 2, 이동, Y축 회전, 이동·회전·스케일 조합을 검사했다.
- 조인트 276개, 컨트롤러 위치 148개, 척추 커브 CV 7개, 몸통 메시 정점 표본 100개가 허용 오차 0.002 이내로 예상 위치를 따랐다.
- 검증 후 `CHARACTER_RIG_GRP`의 이동과 회전은 0, 스케일은 1로 복원했고 위 두 상속 설정은 꺼진 상태로 유지했다.
- 여러 애니메이션 포즈, IK/FK 전환 및 모든 메시 정점은 검증하지 않았다. 별도의 Global Scale 속성은 추가하지 않았다.
