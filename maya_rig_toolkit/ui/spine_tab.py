"""Spine tab registration."""


def register(add_page, actions):
    add_page("척추", "pelvis, spine01–03, chest 순서로 기존 joint 5개를 선택합니다. pelvis joint와 컨트롤은 사용자가 관리합니다.", [
        ("선택한 척추 미리보기", actions["preview_spine"], "선택 joint와 이름 충돌을 읽기 전용 검사"),
        ("선택한 척추 빌드", actions["build_spine"], "새 SPL chain과 spline IK를 추가합니다. ENV와 기존 가이드는 수정하지 않습니다."),
        ("UpChest FK 미리보기", actions["preview_upchest"], "chest result와 UpChest guide를 선택 지정해 검사"),
        ("UpChest 독립 FK 빌드", actions["build_upchest"], "선택한 chest result/UpChest guide로 별도 FK 생성"),
    ])
