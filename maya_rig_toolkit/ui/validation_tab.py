"""Validation tab registration."""


def register(add_page, actions):
    add_page("검증", "진단은 읽기 전용이며 위험한 자동 수정은 하지 않습니다.", [
        ("Rig 전체 검증", actions["validate_scene"], "이름, 계층, joint 행렬/축/길이, solver, skin, scale, cycle 검사"),
    ])
