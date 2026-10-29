# 컨트롤러 규칙 사용 설명

controller_add.json은 controller_rules_dialog.py 창의 Load rules...로 불러오는 설정입니다. JSON은 주석을 지원하지 않아 이 문서에서 설명합니다.

1. Maya Python 탭에서 controller_rules_dialog.py 전체를 실행합니다.
2. Load rules...에서 이 폴더의 JSON을 선택합니다.
3. 조인트를 선택하고 Preview로 확인한 뒤 Create controllers를 누릅니다.
4. 변경한 규칙은 Save rules...로 저장합니다. 자동 저장하지 않습니다.

| 항목 | 설명 |
| --- | --- |
| version | 형식 버전. 현재 1만 지원 |
| radius | 원형 컨트롤러 반지름. 양수 |
| include_descendants | true면 선택 아래 하위 조인트까지 처리 |
| rules | 위에서 처음 일치하는 규칙만 적용 |
| pattern | 이름 패턴. 대소문자와 네임스페이스 무시. *는 임의 문자열, ?는 한 문자 |
| normal | 원의 법선 축. X, Y, Z |
| move | 조인트에 정렬된 placement의 로컬 이동 축. X, Y, Z |
| distance | 씬 길이 단위 거리. 음수는 반대 방향 |

현재 규칙:

- *02*, *03*: X 법선, 이동 없음.
- M_*: Y 법선, 이동 없음.
- Finger*: Z 법선, 로컬 Z 방향으로 1 이동.

Finger02_jnt는 위의 *02* 규칙이 먼저 일치하므로 Finger 규칙이 적용되지 않습니다. 일치하는 패턴이 없으면 건너뜁니다.

컨트롤러와 그룹만 생성합니다. 계층 연결과 조인트 제약은 별도 작업입니다. JSON에는 // 또는 # 주석을 추가하지 마세요.
