# Skeleton Axis Check — Maya 2027

Maya Script Editor의 Python 탭에서 실행합니다.

```python
axis_check = {'__name__': 'skeleton_axis_check'}
exec(compile(open(r'C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts/validation_for_use/check_skeleton_axes.py', encoding='utf-8').read(), 'check_skeleton_axes.py', 'exec'), axis_check)
axis_check['show_dialog']()
```

ENV 루트 또는 조인트를 하나 이상 선택한 뒤 **Check Selection**을 누릅니다. 선택한 루트 자신과 그 아래의 조인트를 검사합니다. 검토 대상 조인트가 목록 맨 위에 빨간 글씨로 표시되며, 조인트를 누르면 아래에 상세 값이 나타납니다. 전체 결과는 Script Editor에도 표시됩니다.

**Previous Review / Next Review**로 검토 대상을 순서대로 볼 수 있습니다. **Select and Frame Joint**는 목록에서 선택한 조인트를 Maya에서 선택하고 뷰에 맞춥니다. 검사 자체는 조인트 속성이나 Maya 선택을 변경하지 않습니다. 다시 전체 ENV를 검사하려면 ENV 루트를 다시 선택한 뒤 Check Selection을 누르세요.

검사 결과에서 조인트를 선택하고 **Exclude Selected Joint**를 누르면 조인트의 짧은 이름이 제외 목록에 추가·저장되고 현재 결과에도 즉시 적용됩니다. 부분 문자열 일치 방식이므로 이 이름을 포함하는 다른 조인트도 제외될 수 있습니다. 제외를 취소하려면 입력란에서 이름을 지우고 Save Exclusions를 누른 다음 다시 검사하세요.

**Exclude names** 입력란에 `pelvis, ankle, hip, scapula`처럼 쉼표로 구분해 입력하고 **Save Exclusions**를 누르면 목록이 저장되고 다음 실행 때 불러옵니다. 입력란에서 이름을 추가하거나 수정하고 지운 뒤 저장할 수 있으며, 전부 지우고 저장하면 모든 제외가 해제됩니다. 영문 대소문자를 구분하지 않고 조인트의 짧은 이름에 해당 문자열이 포함되면 제외합니다. 저장 여부와 관계없이 현재 입력란의 내용이 검사에 적용됩니다. 제외 조인트는 목록에서 EXCLUDED로 표시되고 REVIEW 수와 이전·다음 순회에서 빠집니다. 적용하려면 ENV 루트를 선택하고 다시 **Check Selection**을 누르세요. 설정은 이 폴더의 `skeleton_axis_exclusions.json`에 저장됩니다. Script Editor의 상세 출력은 제외 적용 전 원본 판정입니다.

- `translate`, `rotate`, `jointOrient` 각각에서 절댓값이 허용 오차보다 큰 축이 0개 또는 1개이면 OK이고 2개 이상이면 REVIEW입니다. `rotateAxis`는 값과 사용 축만 참고용으로 표시하며 통과 판정에 포함하지 않습니다.
- `rotateAxis`와 `jointOrient`가 각각 한 축을 사용할 때 같은 축인지 별도로 표시합니다. 서로 다른 축은 자동으로 오류 판정하지 않습니다.
- Translate 오차는 현재 씬의 선형 단위, 각도 오차는 현재 각도 단위입니다. 기본값은 Translate 0.00001, 각도 0.0001이며 창에서 조정할 수 있습니다.
- 허용 오차 이내의 숫자는 결과에도 `0`으로 표시합니다. 실제 Maya 속성 값은 수정하지 않습니다.
- 결과는 현재 프레임의 로컬 채널 숫자에 대한 검사입니다. 축 방향의 정합성, 회전 순서, 채널 잠금·연결, 다른 프레임의 동작 또는 리깅 의도는 검증하지 않습니다. 여러 오일러 성분이 있다고 해서 실제 조인트 방향이 잘못됐다는 뜻은 아닙니다.
