"""Skeleton and ENV tab registration."""


def register(add_page, actions):
    add_page("기존 리그 / DRV·ENV", "이 툴은 가이드 스켈레톤을 만들거나 기존 노드를 정리하지 않습니다. 기존 joint를 선택해 연결 상태를 검사합니다.", [
        ("기존 Rig 구조 분석", actions["analyze_rig"], "RIG root, joint, skinCluster, IK handle, constraint 개수와 다음 작업을 한국어 대화상자로 표시합니다. 씬은 변경하지 않습니다."),
        ("RIG 네이밍·계층 진단 (읽기 전용)", actions["audit_rig_structure"], "선택한 rig 그룹의 이름, 역할, 포함 노드와 개선 이름을 진단합니다. 기존 노드는 변경하지 않습니다."),
        ('선택 DAG 이동 영향 미리보기', actions["preview_structure_migration"], '선택 원본과 목표 그룹 사이의 연결, 키, constraint, skin influence, 월드 행렬을 읽기 전용으로 조사합니다. 노드를 이동하지 않습니다.'),
        ("신규 RIG GRP 계층 미리보기", actions["preview_hierarchy"], "생성할 빈 rig 그룹과 root/motion/cog 계층의 이름 충돌 검사"),
        ("신규 RIG GRP 계층 생성", actions["build_scaffold"], "신규 그룹만 생성합니다. 기존 노드는 이동하거나 수정하지 않습니다."),
        ("Driver → ENV 연결 미리보기", actions["preview_env_bridge"], "ENV rest/skin/회전 연결을 검사하며 씬 변경 없음"),
        ("Driver → ENV 회전 연결", actions["build_env_bridge"], "skin-bound ENV의 rotate만 rest offset으로 연결"),
    ], selectors=[
        ("driver", "Driver 계층", actions["capture_driver_chain"],
         "Driver root 그룹 또는 joint를 선택하세요. 하위 joint들을 자동 수집합니다."),
        ("envelope", "ENV 계층", actions["capture_env_chain"],
         "ENV root 그룹 또는 joint를 선택하세요. 하위 transform과 constraint는 제외하고 joint만 수집합니다."),
        ("controls_parent", "컨트롤 출력 그룹", actions["capture_controls_parent"], "새 컨트롤을 넣을 기존 transform 그룹 하나를 선택합니다."),
        ("skeleton_parent", "계산 체인 출력 그룹", actions["capture_skeleton_parent"], "새 FK/IK/DRV 체인을 넣을 기존 transform 그룹 하나를 선택합니다."),
        ("structure_sources", '이동 원본', actions["capture_structure_sources"],
         '옮길 transform/joint를 선택해 저장합니다. 그룹을 선택하면 하위 전체가 포함됩니다.', '원본 저장'),
        ("structure_destination", '이동 대상 그룹', actions["capture_structure_destination"],
         '목표 transform 그룹 하나를 선택해 저장합니다.', '대상 저장'),
        ("systems_parent", "시스템 출력 그룹", actions["capture_systems_parent"], "새 IK handle과 DG 연결용 transform 그룹을 넣을 기존 그룹 하나를 선택합니다."),
    ])
