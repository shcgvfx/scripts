# 설명: 선택한 조인트들의 월드 위치(조인트 중심)를 순서대로 지나는 CV 커브 하나를 만듭니다.
# 사용: Maya 2027에서 조인트 2개 이상을 선택한 뒤 create_joint_chain_curve() 를 호출합니다.
#     이 파일을 불러오기만 하면 아무것도 실행되지 않습니다.
# 커브: CV Curve Tools 와 같은 방식의 단일 커브이고, degree 는 1(직선 연결)이 기본입니다.
#     degree 를 키우면 커브가 조인트 위치를 벗어나 휘므로, 직선으로 잇는 1 을 씁니다.
#     degree 인자로 1~7(점 개수 - 1 이하)을 직접 줄 수도 있습니다.
# 순서: order='hierarchy' 가 기본이며 선택한 조인트의 부모→자식 체인 순서로 잇습니다.
#     order='selection' 은 선택한 순서를 그대로 씁니다.
# Undo: 한 번의 Ctrl+Z 로 전체를 되돌립니다. 오류가 나면 자동으로 되돌립니다.

import maya.cmds as cmds

MAX_DEGREE = 7
DEFAULT_DEGREE = 1
DEFAULT_NAME = 'joint_chain_crv'


def selected_joints():
    """선택된 조인트를 선택 순서대로(긴 이름으로) 돌려줍니다."""
    return cmds.ls(selection=True, type='joint', long=True) or []


def hierarchy_order(joints):
    """선택한 조인트들을 부모→자식 체인 순서로 정렬합니다.

    조인트마다 선택 범위 안의 조상 수를 세어 그만큼 깊은 쪽을 뒤로 보냅니다.
    같은 깊이면 선택 순서를 유지합니다.
    """
    selected = set(joints)
    ordered = []
    for index, joint in enumerate(joints):
        depth, parent = 0, joint
        while True:
            parent = (cmds.listRelatives(parent, parent=True, fullPath=True) or [None])[0]
            if parent is None:
                break
            if parent in selected:
                depth += 1
        ordered.append((depth, index, joint))
    ordered.sort()
    return [joint for _, _, joint in ordered]


def joint_positions(joints):
    """조인트들의 월드 위치(x, y, z)를 순서대로 돌려줍니다."""
    return [tuple(cmds.xform(joint, query=True, worldSpace=True, translation=True))
            for joint in joints]


def checked_degree(degree, point_count):
    """degree 가 1~7 이고 점 개수로 만들 수 있는지 확인해 돌려줍니다."""
    if degree < 1 or degree > MAX_DEGREE:
        raise ValueError('degree must be between 1 and {}: {}'.format(MAX_DEGREE, degree))
    if degree > point_count - 1:
        raise ValueError('degree {} needs at least {} points, got {}'.format(
            degree, degree + 1, point_count))
    return degree


def create_joint_chain_curve(joints=None, order='hierarchy', name=DEFAULT_NAME,
                             degree=DEFAULT_DEGREE):
    """선택한 조인트들을 잇는 CV 커브 하나를 만들고 그 이름을 돌려줍니다.

    joints: 조인트 이름 목록. None 이면 현재 선택을 씁니다.
    order: 'hierarchy'(부모→자식) 또는 'selection'(선택 순서).
    degree: 기본 1(직선). 1~7 사이에서 점 개수 - 1 이하만 쓸 수 있습니다.
    """
    if order not in ('hierarchy', 'selection'):
        raise ValueError('order must be hierarchy or selection: {}'.format(order))

    joints = list(joints) if joints is not None else selected_joints()
    if len(joints) < 2:
        raise RuntimeError('조인트를 2개 이상 선택하세요. (선택: {}개)'.format(len(joints)))

    if order == 'hierarchy':
        joints = hierarchy_order(joints)

    points = joint_positions(joints)
    degree = checked_degree(degree, len(points))

    cmds.undoInfo(openChunk=True, chunkName='createJointChainCurve')
    try:
        curve = cmds.curve(name=name, degree=degree, point=points, worldSpace=True)
    except Exception:
        cmds.undoInfo(closeChunk=True)
        cmds.undo()
        raise
    cmds.undoInfo(closeChunk=True)
    return curve


def create_joint_chain_curve_from_selection():
    """현재 선택으로 커브를 만드는 실행 진입점입니다."""
    curve = create_joint_chain_curve()
    print('Created {} (degree {})'.format(curve, cmds.getAttr(curve + '.degree')))
    return curve
    
create_joint_chain_curve_from_selection()
