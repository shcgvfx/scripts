# Skeleton Constraint JSON

Maya 2027의 Python Script Editor에서 실행합니다. 경로는 실제 위치에 맞게 수정하세요.

```python
exec(open(r'C:/Users/tkd14/Documents/mca_preferences/MCAEditor/scripts/skeleton/constraint_json.py', encoding='utf-8').read())
show()
```

1. 조인트 또는 상위 그룹을 선택하고 **Export JSON**을 누릅니다. 선택 항목 아래의 조인트를 포함합니다.
2. 대상 루트 조인트 하나를 선택한 뒤 **Import JSON**을 누릅니다. 선택한 루트와 그 아래에서 저장된 이름과 같은 조인트를 찾습니다. 조인트 이름이 중복되거나 없으면 해당 constraint를 건너뜁니다. 타깃은 저장된 경로를 우선하고, 없으면 씬 전체에서 유일한 동일 이름을 찾습니다.
3. 결과와 건너뛴 항목은 대화상자와 Script Editor에 표시됩니다. 가져온 작업은 한 번의 Undo로 되돌릴 수 있습니다.

지원 대상은 parent, point, orient, scale, aim constraint입니다. 조인트의 자식 및 직접 연결된 constraint를 검색합니다. 타깃, 가중치 및 가중치 입력 연결, 오프셋, 직접 연결된 축, 해당 constraint의 보간 및 rest 설정을 저장합니다. 대상 채널이 잠겨 있거나 연결되어 있으면 해당 항목을 건너뜁니다. 타깃이나 조인트가 없거나 이름이 모호해도 건너뜁니다.

constraint 타깃, 가중치 입력 또는 aim up object로 사용하는 커브 컨트롤러의 변환값, 열린·주기적 커브, 표시 색상과 일부 사용자 속성을 함께 저장합니다. 기존 컨트롤러는 변경하지 않고, 없는 경우 원래 부모가 존재해야 생성합니다. 컨트롤러의 부모 계층, 애니메이션 및 일반 연결망은 복원하지 않습니다.

그 외 constraint, blend 노드를 거치는 출력, 가중치 외 설정의 외부 연결, 복잡한 사용자 속성, 닫힌 비주기 커브, 캐시와 애니메이션 레이어는 지원하지 않습니다. 지원하지 않는 항목은 결과에서 확인하세요. JSON 파일은 신뢰할 수 있는 출처에서 사용하세요.
