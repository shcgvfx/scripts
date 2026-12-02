"""Naming convention checks; validation never renames scene objects."""
from dataclasses import dataclass
import re

SIDE = re.compile(r"^(M|L|R)_")
FORBIDDEN = ("_CTRL", "_BND_JNT", "_ZERO", "_ZRO", "_NPO", "_NULL")
SUFFIXES = ("_PLACEMENT_GRP", "_OFFSET_GRP", "_SPACE_GRP", "_CTL", "_ENV", "_FK_JNT", "_IK_JNT", "_DRV_JNT", "_SPL_JNT", "_CVD_JNT", "_JNT", "_IKH", "_EFF", "_CRV", "_LOC", "_GEO", "_GRP")
STRUCTURAL_NAMES = {"CHARACTER_RIG_GRP", "CONTROLS_GRP", "SKELETON_GRP",
                    "ENVELOPE_GRP", "SYSTEMS_GRP", "GEOMETRY_GRP", "SETUP_GRP"}

@dataclass(frozen=True)
class NamingIssue:
    node: str
    message: str

def validate_name(name: str) -> list[NamingIssue]:
    short = name.rsplit("|", 1)[-1]
    # Namespace is metadata, not part of the required side-prefix token.
    short = short.rsplit(":", 1)[-1]
    issues = []
    if any(token.casefold() in short.casefold() for token in FORBIDDEN):
        issues.append(NamingIssue(name, '금지된 접미사 또는 그룹 명칭입니다.'))
    if short.casefold() == "m_placement_ctl":
        issues.append(NamingIssue(name, '마스터 배치 컨트롤은 M_root_CTL 이름을 사용해야 합니다.'))
    if short not in STRUCTURAL_NAMES and not SIDE.match(short):
        issues.append(NamingIssue(name, "M_, L_, R_ 측면 접두사가 없습니다."))
    if not any(short.endswith(suffix) for suffix in SUFFIXES):
        issues.append(NamingIssue(name, "표준 노드 접미사가 없습니다."))
    return issues

def suggest_canonical_name(name: str, node_type: str | None = None) -> str | None:
    """Suggest a deterministic suffix/prefix normalization without editing Maya.

    Anatomical names are preserved except the known ``sholder`` typo. A result
    is only a proposal; callers must still check collisions and dependencies.
    """
    full_leaf = name.rsplit("|", 1)[-1]
    namespace, separator, leaf = full_leaf.rpartition(":")
    if not separator:
        namespace, leaf = "", full_leaf

    original = leaf
    if leaf.casefold().startswith("pasted__"):
        leaf = leaf[len("pasted__"):]
    side_match = re.match(r"^([mlr])_(.*)$", leaf, re.IGNORECASE)
    if side_match:
        leaf = side_match.group(1).upper() + "_" + side_match.group(2)

    leaf = re.sub(r"sholder", "shoulder", leaf, flags=re.IGNORECASE)
    if leaf.casefold() == "m_placement_ctl":
        leaf = "M_root_CTL"
    else:
        lowered = leaf.casefold()
        canonical_suffixes = (
            ("_placement_grp", "_PLACEMENT_GRP"),
            ("_offset_grp", "_OFFSET_GRP"),
            ("_space_grp", "_SPACE_GRP"),
            ("_fk_jnt", "_FK_JNT"), ("_ik_jnt", "_IK_JNT"),
            ("_drv_jnt", "_DRV_JNT"), ("_spl_jnt", "_SPL_JNT"),
            ("_cvd_jnt", "_CVD_JNT"), ("_ikh", "_IKH"),
            ("_eff", "_EFF"), ("_crv", "_CRV"), ("_loc", "_LOC"),
            ("_geo", "_GEO"), ("_bnd_jnt", "_ENV"),
            ("_placement", "_PLACEMENT_GRP"),
            ("_offset", "_OFFSET_GRP"),
            ("_ctrl", "_CTL"), ("_ctl", "_CTL"),
            ("_env", "_ENV"), ("_jnt", "_JNT"), ("_grp", "_GRP"),
        )
        for suffix, canonical in canonical_suffixes:
            if lowered.endswith(suffix):
                leaf = leaf[:-len(suffix)] + canonical
                break
        else:
            if node_type == "joint":
                if lowered.endswith("_fk"):
                    leaf = leaf[:-3] + "_FK_JNT"
                elif lowered.endswith("_ik"):
                    leaf = leaf[:-3] + "_IK_JNT"

    if leaf == original:
        return None
    return (namespace + separator if separator else "") + leaf

