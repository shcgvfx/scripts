# 설명: 조인트 이름 패턴에 따라 원형 컨트롤러의 축·반지름·이동 거리를 지정하는 창입니다.
# 사용: Maya 2024 또는 2027 Python 탭에서 전체 실행합니다. import만 해도 창이 열립니다.
# 조인트 선택 -> Add rule 또는 Load rules -> Preview -> Create controllers 순서로 사용합니다.
# Radius는 양수 반지름, Include descendant joints는 하위 조인트 포함 옵션입니다.
# 패턴은 대소문자와 네임스페이스를 무시하며 위에서 처음 일치한 규칙만 적용합니다.
# Normal은 원의 법선, Move는 조인트에 정렬된 로컬 이동 축, Distance는 씬 단위 거리입니다.
# 음수는 반대 방향입니다. Up/Down으로 우선순위를 바꾸고 Save rules로 저장하세요.
# rules/controller_add.json은 Load rules로 직접 불러옵니다. 세부 필드는 rules/README.md 참고.
# 기존 이름은 건너뜁니다. 컨트롤러 그룹만 만들며 조인트 제약·컨트롤러 계층 연결은 별도입니다.
# Undo를 켜세요. 생성 실패 시 해당 작업은 복원되며 성공 시 Ctrl+Z로 취소합니다.

"""Maya 2024/2027: run this file in a Python tab to open the controller dialog.

Patterns use shell wildcards (*, ?, [abc]), ignoring case and namespaces.
The first matching row wins. Distances use current Maya scene units.
Existing controller scripts and joints are never edited.
"""

import fnmatch
import json
import math

import maya.cmds as cmds


WINDOW = "mcaControllerRulesDialog"
AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}


class ControllerRulesDialog:
    def __init__(self):
        self.rows = []
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        self.window = cmds.window(
            WINDOW, title="Controller Rules - Maya 2024/2027", widthHeight=(820, 550)
        )
        main = cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
        cmds.text(label="Select joints, then Preview or Create. First matching rule wins.", align="left")
        cmds.text(label="Pattern: * = any text, ? = one character. Case/namespace ignored.", align="left")
        cmds.text(label="Normal and movement axes follow each joint's local orientation. Signed distance = scene units.", align="left")
        cmds.rowLayout(numberOfColumns=3)
        self.radius = cmds.floatFieldGrp(label="Radius", value1=1.0, precision=3)
        self.descendants = cmds.checkBox(label="Include descendant joints", value=False)
        cmds.button(label="Add rule", command=lambda *_: self.add_row())
        cmds.setParent(main)
        cmds.rowLayout(numberOfColumns=2)
        cmds.button(label="Save rules...", width=180, command=lambda *_: self.save_rules())
        cmds.button(label="Load rules...", width=180, command=lambda *_: self.load_rules())
        cmds.setParent(main)
        cmds.rowLayout(numberOfColumns=6, columnWidth6=(230, 100, 100, 110, 110, 70))
        for label in ("Joint name pattern", "Normal axis", "Move axis", "Distance", "Priority", ""):
            cmds.text(label=label)
        cmds.setParent(main)
        scroll = cmds.scrollLayout(height=210, childResizable=True)
        self.rule_layout = cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
        cmds.setParent(main)
        cmds.rowLayout(numberOfColumns=2)
        cmds.button(label="Preview (no scene changes)", width=260, command=lambda *_: self.preview())
        cmds.button(label="Create controllers", width=260, command=lambda *_: self.create())
        cmds.setParent(main)
        self.output = cmds.scrollField(editable=False, wordWrap=False, height=180)
        cmds.showWindow(self.window)

    def add_row(self, pattern="", normal="Y", move="Y", distance=0.0):
        cmds.setParent(self.rule_layout)
        layout = cmds.rowLayout(numberOfColumns=7)
        row = {"layout": layout}
        row["pattern"] = cmds.textField(text=pattern, width=230)
        for key, value in (("normal", normal), ("move", move)):
            row[key] = cmds.optionMenu(width=100)
            for axis in AXES:
                cmds.menuItem(label=axis)
            cmds.optionMenu(row[key], edit=True, value=value)
        row["distance"] = cmds.floatField(value=distance, precision=3, width=110)
        cmds.button(label="Up", width=52, command=lambda *_: self.reorder(row, -1))
        cmds.button(label="Down", width=52, command=lambda *_: self.reorder(row, 1))
        cmds.button(label="Remove", width=70, command=lambda *_: self.remove(row))
        self.rows.append(row)
        cmds.setParent(self.rule_layout)

    def values(self):
        return [(
            cmds.textField(row["pattern"], query=True, text=True).strip(),
            cmds.optionMenu(row["normal"], query=True, value=True),
            cmds.optionMenu(row["move"], query=True, value=True),
            cmds.floatField(row["distance"], query=True, value=True),
        ) for row in self.rows]

    def reorder(self, row, direction):
        index = self.rows.index(row)
        other = index + direction
        if not 0 <= other < len(self.rows):
            return
        values = self.values()
        values[index], values[other] = values[other], values[index]
        for existing in self.rows:
            cmds.deleteUI(existing["layout"])
        self.rows = []
        for value in values:
            self.add_row(*value)

    def remove(self, row):
        self.rows.remove(row)
        cmds.deleteUI(row["layout"])

    def save_rules(self):
        try:
            rules = self.values()
            if not rules or any(not rule[0] for rule in rules):
                raise ValueError("Add rules and fill in every pattern before saving.")
            radius = cmds.floatFieldGrp(self.radius, query=True, value1=True)
            if not math.isfinite(radius) or radius <= 0:
                raise ValueError("Radius must be a positive finite number.")
            if any(not math.isfinite(rule[3]) for rule in rules):
                raise ValueError("Distances must be finite numbers.")
            paths = cmds.fileDialog2(fileMode=0, caption="Save Controller Rules",
                                     fileFilter="Controller rules (*.json)")
            if not paths:
                return
            path = paths[0]
            if not path.lower().endswith(".json"):
                path += ".json"
            data = {
                "version": 1,
                "radius": radius,
                "include_descendants": cmds.checkBox(self.descendants, query=True, value=True),
                "rules": [dict(zip(("pattern", "normal", "move", "distance"), rule)) for rule in rules],
            }
            with open(path, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            self.report(["Saved rules: " + path])
        except Exception as error:
            self.report(["Save failed: " + str(error)])
            cmds.warning(str(error))

    def load_rules(self):
        try:
            paths = cmds.fileDialog2(fileMode=1, caption="Load Controller Rules",
                                     fileFilter="Controller rules (*.json)")
            if not paths:
                return
            with open(paths[0], "r", encoding="utf-8-sig") as stream:
                data = json.load(stream)
            if not isinstance(data, dict) or data.get("version") != 1:
                raise ValueError("Unsupported rules file version.")
            radius = data.get("radius")
            if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
                raise ValueError("Invalid radius in rules file.")
            descendants = data.get("include_descendants", False)
            if not isinstance(descendants, bool):
                raise ValueError("Invalid descendant setting.")
            raw_rules = data.get("rules")
            if not isinstance(raw_rules, list):
                raise ValueError("Rules must be a list.")
            rules = []
            for item in raw_rules:
                if not isinstance(item, dict):
                    raise ValueError("Each rule must be an object.")
                pattern = item.get("pattern")
                normal, move = item.get("normal"), item.get("move")
                distance = item.get("distance")
                if not isinstance(pattern, str) or not pattern.strip():
                    raise ValueError("Each rule needs a non-empty pattern.")
                if not isinstance(normal, str) or not isinstance(move, str) or normal not in AXES or move not in AXES:
                    raise ValueError("Axes must be X, Y or Z.")
                if isinstance(distance, bool) or not isinstance(distance, (int, float)) or not math.isfinite(distance):
                    raise ValueError("Invalid rule distance.")
                rules.append((pattern.strip(), normal, move, distance))
            # Validate the entire file before replacing any displayed settings.
            for row in self.rows:
                cmds.deleteUI(row["layout"])
            self.rows = []
            for rule in rules:
                self.add_row(*rule)
            cmds.floatFieldGrp(self.radius, edit=True, value1=radius)
            cmds.checkBox(self.descendants, edit=True, value=descendants)
            self.report(["Loaded {} rules: {}".format(len(rules), paths[0])])
        except Exception as error:
            self.report(["Load failed: " + str(error)])
            cmds.warning(str(error))

    def plan(self):
        rules = self.values()
        if not rules or any(not rule[0] for rule in rules):
            raise ValueError("Add rules and fill in every pattern.")
        radius = cmds.floatFieldGrp(self.radius, query=True, value1=True)
        if not math.isfinite(radius) or radius <= 0:
            raise ValueError("Radius must be a positive finite number.")
        if any(not math.isfinite(rule[3]) for rule in rules):
            raise ValueError("Distances must be finite numbers.")
        joints = cmds.ls(selection=True, type="joint", long=True) or []
        if not joints:
            raise ValueError("Select at least one joint.")
        if cmds.checkBox(self.descendants, query=True, value=True):
            for joint in list(joints):
                joints.extend(cmds.listRelatives(joint, allDescendents=True, fullPath=True, type="joint") or [])
        plan, messages, reserved = [], [], set()
        for joint in sorted(set(joints), key=lambda name: (name.count("|"), name)):
            short = joint.rsplit("|", 1)[-1]
            match_name = short.rsplit(":", 1)[-1].casefold()
            rule = next((rule for rule in rules if fnmatch.fnmatchcase(match_name, rule[0].casefold())), None)
            if rule is None:
                messages.append("SKIP (no rule): " + joint)
                continue
            # Match the naming convention in add_controller_with_y_axis.py.
            base = short.rsplit("_", 1)[0]
            names = [base + suffix for suffix in ("_ctrl", "_placement", "_offset")]
            if any(cmds.objExists(name) or name in reserved for name in names):
                messages.append("SKIP (name already exists or duplicated): " + joint)
                continue
            reserved.update(names)
            plan.append((joint, names, rule))
            messages.append("{} | {} | normal {} | move {} {:+g}".format(joint, rule[0], rule[1], rule[2], rule[3]))
        return plan, radius, messages

    def report(self, lines):
        cmds.scrollField(self.output, edit=True, text="\n".join(lines))

    def preview(self):
        try:
            plan, radius, messages = self.plan()
            self.report(["Preview: {} controllers; radius {:g}".format(len(plan), radius)] + messages)
        except Exception as error:
            self.report([str(error)])
            cmds.warning(str(error))

    def create(self):
        try:
            plan, radius, messages = self.plan()
            if not plan:
                self.report(["Nothing to create."] + messages)
                return
            if not cmds.undoInfo(query=True, state=True):
                raise RuntimeError("Enable Maya Undo before creating controllers.")
            selection = cmds.ls(selection=True, long=True) or []
            mutated = False
            cmds.undoInfo(openChunk=True, chunkName="CreateControllersByRules")
            try:
                for joint, names, rule in plan:
                    ctrl_name, placement_name, offset_name = names
                    pattern, normal, move, distance = rule
                    ctrl = cmds.circle(name=ctrl_name, normal=AXES[normal], radius=radius,
                                       degree=3, sections=16, constructionHistory=False)[0]
                    mutated = True
                    placement = cmds.createNode("transform", name=placement_name)
                    offset = cmds.createNode("transform", name=offset_name, parent=placement)
                    cmds.parent(ctrl, offset)
                    cmds.matchTransform(placement, joint, position=True, rotation=True)
                    delta = [component * distance for component in AXES[move]]
                    if distance:
                        cmds.move(*delta, placement, relative=True, objectSpace=True, worldSpaceDistance=True)
                cmds.select(selection, replace=True)
            except Exception:
                cmds.undoInfo(closeChunk=True)
                if mutated:
                    cmds.undo()
                raise
            else:
                cmds.undoInfo(closeChunk=True)
            self.report(["Created {} controllers. Undo: Ctrl+Z".format(len(plan))] + messages)
        except Exception as error:
            self.report(["Creation failed: " + str(error)])
            cmds.warning(str(error))


controller_rules_dialog = ControllerRulesDialog()
