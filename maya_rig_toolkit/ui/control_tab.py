"""Controls tab registration."""


def register(add_page, actions):
    add_page("컨트롤", "선택 joint 위치에 컨트롤을 추가합니다. 원본 joint와 skinCluster는 수정하지 않습니다.", [
        ("선택 갱신", actions["refresh_selection"], "현재 Maya 선택 목록 표시"),
        ("선택 joint에 컨트롤 생성", actions["build_controls"], "이름 충돌 시 중단하고 기존 노드를 보존"),
        ("선택 Pelvis 컨트롤에 COG 연결 미리보기", actions["preview_cog"],
         "M_pelvis_CTL을 선택하고, 신규 RIG 계층의 M_cog_CTL이 있는지와 안전 연결 조건을 검사합니다."),
        ("선택 Pelvis 컨트롤에 COG 연결", actions["build_cog"],
         "확인 후 M_cog를 pelvis 위치에 맞추고 pelvis placement에 새 parentConstraint를 추가합니다."),
        ("선택 컨트롤 기본값 복원", actions["reset_controls"], "연결/잠금 채널과 애니메이션 키는 보존"),
    ])
