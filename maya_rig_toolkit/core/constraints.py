"""Constraint creation helpers with explicit constraint intent."""
def create_constraint(cmds, kind, driver, driven, name, maintain_offset=True):
    creators = {"point": cmds.pointConstraint, "orient": cmds.orientConstraint,
                "parent": cmds.parentConstraint, "scale": cmds.scaleConstraint}
    if kind not in creators:
        raise ValueError("지원하지 않는 제약 종류: " + kind)
    if cmds.objExists(name):
        raise RuntimeError("동일 이름 노드가 이미 있습니다: " + name)
    return creators[kind](driver, driven, name=name, maintainOffset=maintain_offset)[0]
