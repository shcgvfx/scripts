# Prefix / Suffix Rename (Maya 2024)

Maya Script Editor의 **Python** 탭에서 실행:

```python
import runpy
runpy.run_path(
    r"C:\Users\tkd14\Documents\mca_preferences\MCAEditor\scripts\rename\rename_dialog.py",
    run_name="__main__",
)
```

1. Outliner에서 이름을 바꿀 대상을 여러 개 선택합니다.
2. Prefix와 Suffix를 입력합니다. 한쪽만 입력해도 됩니다.
3. **Add Prefix / Suffix**를 누릅니다.

예: `arm`에 Prefix `L_`, Suffix `_JNT` → `L_arm_JNT`.

- 버튼을 누르는 시점의 선택 대상만 변경합니다. 자식은 자동 포함하지 않습니다.
- 영문, 숫자, 밑줄을 입력할 수 있습니다. 최종 이름은 영문 또는 밑줄로 시작해야 합니다.
- 네임스페이스를 유지합니다. 선택하지 않은 shape 이름은 변경하지 않습니다.
- 이름이 충돌하면 Maya가 고유한 이름을 자동 부여합니다.
- 잠긴 노드와 레퍼런스 노드는 건너뛰고 Script Editor에 이유를 표시합니다.
- 반복 적용하면 입력한 문자가 다시 추가됩니다. 적용 1회는 Ctrl+Z 1회로 취소합니다.

공식 명령어 문서:
- https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/rename.html
- https://help.autodesk.com/cloudhelp/2024/ENU/Maya-Tech-Docs/CommandsPython/ls.html
