"""Leg and foot tab registration."""


def register(add_page, actions):
    add_page("다리 IK / FK", "hip → knee → ankle → ball → toe 순으로 기존 비스킨 joint 5개를 선택합니다. 발 pivot은 선택 관절의 위치에서 자동 산출합니다.", [
        ("선택한 다리 미리보기", actions["preview_leg"], "solver와 선택 joint를 읽기 전용으로 검사"),
        ("다리 FK / IK / DRV 빌드", actions["build_leg"], "기존 가이드와 ENV를 수정하지 않고 새 계산 체인과 reverse foot 추가"),
        ("선택 결과에 FK 맞춤", actions["match_fk"], "선택한 DRV 포즈에 FK placement를 맞추고 FK로 전환"),
        ("선택 결과에 IK / PV 맞춤", actions["match_ik"], "선택한 DRV 포즈에 IK/PV placement를 맞추고 IK로 전환"),
    ])
