"""Maya matrix comparison helpers for row-major world-matrix payloads."""
import math


def matrix_max_delta(a, b):
    if len(a) != 16 or len(b) != 16:
        raise ValueError("행렬 데이터는 각각 16개 값이어야 합니다.")
    return max(abs(float(x) - float(y)) for x, y in zip(a, b))


def matrix_delta_report(a, b):
    """Report positional and rotational world-matrix differences for Maya matrices."""
    if len(a) != 16 or len(b) != 16:
        raise ValueError("행렬 데이터는 각각 16개 값이어야 합니다.")
    from maya.api import OpenMaya as om2

    first = om2.MTransformationMatrix(om2.MMatrix(a))
    second = om2.MTransformationMatrix(om2.MMatrix(b))
    first_position = [float(value) for value in a[12:15]]
    second_position = [float(value) for value in b[12:15]]
    translation_delta = math.sqrt(sum((x - y) ** 2
                                      for x, y in zip(first_position, second_position)))
    first_rotation = first.rotation(asQuaternion=True)
    second_rotation = second.rotation(asQuaternion=True)
    relative_rotation = first_rotation.inverse() * second_rotation
    angle = abs(float(relative_rotation.asAxisAngle()[1]))
    angle = min(angle, abs(2.0 * math.pi - angle))
    return {"matrixMaxDelta": matrix_max_delta(a, b),
            "translationDistance": translation_delta,
            "rotationDegrees": math.degrees(angle)}
