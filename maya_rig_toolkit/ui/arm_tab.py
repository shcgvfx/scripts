"""Arm tab registration."""


def register(add_page, actions):
    add_page("팔 IK / FK", "shoulder → elbow → wrist 순으로 기존 비스킨 joint 3개를 선택합니다. 대상 attachment와 출력 그룹은 씬에서 선택 지정합니다.", [
        ("선택한 팔 미리보기", actions["preview_arm"], "기존 joint와 이름 충돌을 읽기 전용으로 검사"),
        ("팔 FK / IK / DRV 빌드", actions["build_arm"], "기존 가이드와 ENV를 수정하지 않고 새 계산 체인과 컨트롤 추가"),
        ("선택 결과에 FK 맞춤", actions["match_fk"], "선택한 DRV 포즈에 FK placement를 맞추고 FK로 전환"),
        ("선택 결과에 IK / PV 맞춤", actions["match_ik"], "선택한 DRV 포즈에 IK/PV placement를 맞추고 IK로 전환"),
    ])
