"""Selection-driven hand and face module UI."""


def register(add_page, actions):
    selectors = [
        ("hand_wrist", "손목 결과 joint", actions["capture_hand_wrist"],
         "최종 wrist 결과 joint 하나를 Outliner에서 선택해 지정합니다."),
    ]
    for finger in ("thumb", "index", "middle", "ring", "pinky"):
        selectors.append(("hand_" + finger, finger.capitalize() + " finger 시작 joint / guide 체인",
                          actions["capture_hand_" + finger],
                          "해당 finger 시작 joint 하나를 선택하거나 연속된 guide joint만 선택하세요. 손목이나 다른 finger가 포함된 분기 root는 선택하지 마세요."))
    selectors.extend([
        ("face_neck", "목 guide 체인", actions["capture_face_neck"], "연속된 neck guide joint를 선택해 지정합니다."),
        ("face_head", "Head guide joint", actions["capture_face_head"], "head guide joint 하나를 지정합니다."),
        ("face_jaw", "Jaw guide joint", actions["capture_face_jaw"], "jaw guide joint 하나를 지정합니다."),
        ("face_tongue", "Tongue 4 joint 체인", actions["capture_face_tongue"], "Tongue01–04 guide를 연속 선택해 지정합니다."),
        ("face_headAttachment", "Head 결과 attachment", actions["capture_face_head_attachment"], "head가 따라갈 기존 결과 joint 하나를 지정합니다."),
        ("face_neckAttachment", "Neck base attachment", actions["capture_face_neck_attachment"], "neck 시작점이 따라갈 기존 결과 joint 하나를 지정합니다."),
        ("face_eye_L", "왼쪽 Eye guide (선택)", actions["capture_face_eye_L"], "왼쪽 eye guide joint 하나를 지정합니다."),
        ("face_tooth_upper", "Upper Teeth guide (선택)", actions["capture_face_tooth_upper"], "Upper teeth 대표 guide joint 하나를 지정합니다."),
        ("face_tooth_lower", "Lower Teeth guide (선택)", actions["capture_face_tooth_lower"], "Lower teeth 대표 guide joint 하나를 지정합니다."),
    ])
    for feature, label in (("upperEyelid", "Upper eyelid"), ("lowerEyelid", "Lower eyelid"),
                           ("eyebrow", "Eyebrow"), ("cheek", "Cheek"), ("nose", "Nose"),
                           ("upperLip", "Upper lip"), ("lowerLip", "Lower lip"),
                           ("lipCorner", "Lip corner")):
        key = "face_feature_" + feature
        selectors.append((key, label + " 가이드 (선택)", actions["capture_" + key],
                          "해당 feature의 driver guide joint를 하나 이상 선택해 묶어 지정합니다."))

    add_page("손 / 얼굴",
             "모든 입력은 Outliner에서 joint를 선택한 뒤 각 지정 버튼으로 기억시킵니다. "
             "기존 ENV/skinned guide는 빌드 입력으로 허용되지 않습니다. 먼저 각 입력을 지정하고 미리보기에서 충돌과 계층을 확인하세요.", [
        ("선택 손목에서 다섯 손가락 자동 지정", actions["capture_hand_hierarchy"],
         "손목 결과 joint 하나를 선택합니다. 아래에서 이름으로 구분되는 다섯 개의 비분기 finger chain을 찾아 지정합니다. 씬은 변경하지 않습니다."),
        ("손 FK 가이드 미리보기", actions["preview_hand"], "지정한 wrist와 다섯 finger guide chain을 검사합니다. 씬은 바뀌지 않습니다."),
        ("손 FK 모듈 빌드", actions["build_hand"], "별도 driver chain과 FK controls를 만들고 확인창을 띄웁니다."),
        ("목 / 얼굴 가이드 미리보기", actions["preview_face"], "neck/head/jaw/tongue 및 선택한 face/eye/teeth 가이드를 검사합니다."),
        ("목 / 얼굴 모듈 빌드", actions["build_face"], "명시한 guide만 새 driver/control로 생성하고 확인을 요청합니다."),
    ], selectors=selectors)
