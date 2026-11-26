
import maya.cmds as cmds
import maya.api.OpenMaya as om


class PrecisePVCreator:

    WINDOW = "PrecisePVCreatorV6"

    AXIS_OPTIONS = [
        "+Right",
        "-Right",
        "+Up",
        "-Up",
        "+Forward",
        "-Forward"
    ]

    def __init__(self):

        self.joints = []
        self.data = None

        self.loc = None
        self.zero = None
        self.help_grp = None
        self.axis_help_grp = None

        self.build_ui()

    # ========================================
    # 1. BUILD UI
    # ========================================

    def build_ui(self):

        if cmds.window(self.WINDOW, exists=True):
            cmds.deleteUI(self.WINDOW)

        self.window = cmds.window(
            self.WINDOW,
            title="Precise PV Creator V6",
            widthHeight=(460, 760),
            sizeable=True
        )

        cmds.scrollLayout(childResizable=True)

        cmds.columnLayout(
            adjustableColumn=True,
            rowSpacing=7
        )

        cmds.text(
            label="PRECISE POLE VECTOR CREATOR",
            font="boldLabelFont",
            height=35
        )

        cmds.text(
            label="Manual XYZ Axis Configuration",
            height=25
        )

        # ------------------------------------
        # Joint selection
        # ------------------------------------

        cmds.frameLayout(
            label="1. Joint Selection",
            collapsable=True
        )

        cmds.columnLayout(
            adjustableColumn=True,
            rowSpacing=5
        )

        self.joint_text = cmds.text(
            label="Select Hip, Knee and Ankle.",
            align="left",
            height=65
        )

        cmds.button(
            label="Load Selected 3 Joints",
            height=35,
            command=self.load_joints
        )

        cmds.setParent("..")
        cmds.setParent("..")

        # ------------------------------------
        # Axis orientation
        # ------------------------------------

        cmds.frameLayout(
            label="2. Local Axis Orientation",
            collapsable=True
        )

        cmds.columnLayout(
            adjustableColumn=True,
            rowSpacing=7
        )

        self.x_menu = self.create_axis_menu(
            "X Axis", "+Right"
        )

        self.y_menu = self.create_axis_menu(
            "Y Axis", "+Up"
        )

        self.z_menu = self.create_axis_menu(
            "Z Axis", "+Forward"
        )

        # Auto Calculate defaults to NONE.
        # All XYZ menus are enabled.

        self.auto_axis = cmds.optionMenuGrp(
            label="Auto Calculate",
            columnWidth2=(110, 270),
            changeCommand=self.axis_changed
        )

        for item in ("None", "X", "Y", "Z"):
            cmds.menuItem(label=item)

        cmds.optionMenuGrp(
            self.auto_axis,
            e=True,
            value="None"
        )

        self.allow_mirror = cmds.checkBox(
            label="Allow mirrored / negative scale",
            value=False,
            changeCommand=self.axis_changed
        )

        cmds.text(
            label="Up: Ankle to Hip",
            align="left"
        )

        cmds.text(
            label="Forward: Circle Center to Knee",
            align="left"
        )

        cmds.text(
            label="Right: Up cross Forward",
            align="left"
        )

        self.axis_status = cmds.text(
            label="",
            height=50,
            align="left"
        )

        cmds.button(
            label="Reset Default Axes",
            height=30,
            command=self.reset_axes
        )

        cmds.setParent("..")
        cmds.setParent("..")

        # ------------------------------------
        # PV settings
        # ------------------------------------

        cmds.frameLayout(
            label="3. PV Settings",
            collapsable=True
        )

        cmds.columnLayout(
            adjustableColumn=True,
            rowSpacing=7
        )

        self.distance = cmds.floatSliderGrp(
            label="PV Distance",
            field=True,
            minValue=0.05,
            maxValue=2.0,
            fieldMinValue=0.001,
            fieldMaxValue=100.0,
            value=0.5,
            step=0.05
        )

        self.loc_size = cmds.floatSliderGrp(
            label="Locator Size",
            field=True,
            minValue=0.01,
            maxValue=0.2,
            fieldMinValue=0.001,
            fieldMaxValue=10.0,
            value=0.05,
            step=0.01
        )

        self.show_help = cmds.checkBox(
            label="Create HELP Geometry",
            value=True
        )

        self.show_spheres = cmds.checkBox(
            label="Create Hip and Ankle Spheres",
            value=True
        )

        self.show_axis_help = cmds.checkBox(
            label="Create RGB Axis Helpers",
            value=True
        )

        cmds.setParent("..")
        cmds.setParent("..")

        # ------------------------------------
        # Action buttons
        # ------------------------------------

        cmds.separator(height=12, style="in")

        cmds.button(
            label="CREATE PV LOCATOR",
            height=45,
            backgroundColor=(0.25, 0.45, 0.30),
            command=self.create_pv
        )

        cmds.button(
            label="UPDATE PV ORIENTATION",
            height=40,
            backgroundColor=(0.25, 0.35, 0.50),
            command=self.update_orientation
        )

        cmds.button(
            label="Select PV Locator",
            height=30,
            command=self.select_pv
        )

        cmds.button(
            label="Toggle HELP Visibility",
            height=30,
            command=self.toggle_help
        )

        cmds.button(
            label="Close",
            height=28,
            command=lambda *_: cmds.deleteUI(
                self.WINDOW
            )
        )

        self.axis_changed()

        cmds.showWindow(self.window)

    # ========================================
    # 2. AXIS DROPDOWN
    # ========================================

    def create_axis_menu(self, label, default):

        menu = cmds.optionMenuGrp(
            label=label,
            columnWidth2=(110, 270),
            changeCommand=self.axis_changed
        )

        for option in self.AXIS_OPTIONS:
            cmds.menuItem(label=option)

        cmds.optionMenuGrp(
            menu,
            e=True,
            value=default,
            enable=True
        )

        return menu

    # ========================================
    # 3. LOAD SELECTED JOINTS
    # ========================================

    def load_joints(self, *_):

        joints = cmds.ls(
            sl=True,
            long=True,
            type="joint"
        )

        if len(joints) != 3:

            cmds.warning(
                "Select exactly three joints."
            )

            return False

        joints.sort(
            key=lambda j: j.count("|")
        )

        hip, knee, ankle = joints

        knee_parent = cmds.listRelatives(
            knee,
            parent=True,
            fullPath=True
        ) or []

        ankle_parent = cmds.listRelatives(
            ankle,
            parent=True,
            fullPath=True
        ) or []

        if not knee_parent or knee_parent[0] != hip:

            cmds.warning(
                "Knee must be a direct child of Hip."
            )

            return False

        if not ankle_parent or ankle_parent[0] != knee:

            cmds.warning(
                "Ankle must be a direct child of Knee."
            )

            return False

        self.joints = joints

        cmds.text(
            self.joint_text,
            e=True,
            label=(
                "Hip: " + hip.split("|")[-1]
                + "\nKnee: " + knee.split("|")[-1]
                + "\nAnkle: " + ankle.split("|")[-1]
            )
        )

        return True

    # ========================================
    # 4. UTILITY FUNCTIONS
    # ========================================

    @staticmethod
    def xyz(v):

        return (v.x, v.y, v.z)

    @staticmethod
    def get_pos(obj):

        return om.MVector(
            cmds.xform(
                obj,
                q=True,
                ws=True,
                t=True
            )
        )

    @staticmethod
    def long_name(obj):

        return cmds.ls(
            obj,
            long=True
        )[0]

    @staticmethod
    def set_color(obj, color):

        shapes = cmds.listRelatives(
            obj,
            shapes=True,
            fullPath=True
        ) or []

        for shape in shapes:

            cmds.setAttr(
                shape + ".overrideEnabled", 1
            )

            cmds.setAttr(
                shape + ".overrideColor", color
            )

    # ========================================
    # 5. CALCULATE RP GEOMETRY
    # ========================================

    def calculate_geometry(self):

        A, B, C = [
            self.get_pos(j)
            for j in self.joints
        ]

        # A = Hip
        # B = Knee
        # C = Ankle

        L1 = (B - A).length()
        L2 = (C - B).length()
        d = (C - A).length()

        total = L1 + L2

        eps = max(total, 1.0) * 1e-7

        if min(L1, L2, d) < eps:

            raise RuntimeError(
                "Invalid joint positions."
            )

        # Hip -> Ankle

        axis = (C - A).normal()

        # ------------------------------------
        # Two-sphere intersection circle
        # ------------------------------------

        x = (
            L1**2 - L2**2 + d**2
        ) / (2.0 * d)

        center = A + axis * x

        # ------------------------------------
        # Knee radial direction
        # ------------------------------------

        radial = B - center

        radial = radial - axis * (
            radial * axis
        )

        radius = radial.length()

        if radius < eps:

            raise RuntimeError(
                "IK singularity detected. "
                "Bend the knee slightly first."
            )

        # ------------------------------------
        # Reference local coordinate system
        # ------------------------------------

        # Y: Ankle -> Hip

        up = (A - C).normal()

        # Z: Center -> Knee

        forward = radial.normal()

        forward = (
            forward - up * (forward * up)
        ).normal()

        # X: Right-handed reference normal

        right = (
            up ^ forward
        ).normal()

        forward = (
            right ^ up
        ).normal()

        # Geometric RP normal

        normal = (
            axis ^ forward
        ).normal()

        # ------------------------------------
        # PV position
        # ------------------------------------

        distance_scale = cmds.floatSliderGrp(
            self.distance,
            q=True,
            value=True
        )

        if distance_scale <= 0:

            raise RuntimeError(
                "PV distance must be positive."
            )

        offset = total * distance_scale

        pv = center + forward * (
            radius + offset
        )

        size = total * cmds.floatSliderGrp(
            self.loc_size,
            q=True,
            value=True
        )

        if size <= 0:

            raise RuntimeError(
                "Locator size must be positive."
            )

        # Naming

        name = self.joints[1].split("|")[-1]
        name = name.replace(":", "_")

        if name.lower().endswith("_jnt"):
            name = name[:-4]

        return {
            "hip": A,
            "knee": B,
            "ankle": C,

            "L1": L1,
            "L2": L2,
            "distance": d,
            "total": total,

            "axis": axis,
            "normal": normal,

            "center": center,
            "radius": radius,

            "right": right,
            "up": up,
            "forward": forward,

            "pv": pv,
            "size": size,
            "name": name
        }

    # ========================================
    # 6. AXIS VECTOR OPTIONS
    # ========================================

    def get_axis_vectors(self, data=None):

        if data is None:

            right = om.MVector(1, 0, 0)
            up = om.MVector(0, 1, 0)
            forward = om.MVector(0, 0, 1)

        else:

            right = data["right"]
            up = data["up"]
            forward = data["forward"]

        return {

            "+Right": right,
            "-Right": -right,

            "+Up": up,
            "-Up": -up,

            "+Forward": forward,
            "-Forward": -forward

        }

    # ========================================
    # 7. GET REQUESTED ORIENTATION
    # ========================================

    def get_orientation(self, data=None):

        vectors = self.get_axis_vectors(data)

        X = vectors[
            cmds.optionMenuGrp(
                self.x_menu,
                q=True,
                value=True
            )
        ]

        Y = vectors[
            cmds.optionMenuGrp(
                self.y_menu,
                q=True,
                value=True
            )
        ]

        Z = vectors[
            cmds.optionMenuGrp(
                self.z_menu,
                q=True,
                value=True
            )
        ]

        auto = cmds.optionMenuGrp(
            self.auto_axis,
            q=True,
            value=True
        )

        # ------------------------------------
        # Optional automatic axis calculation
        # ------------------------------------

        if auto == "X":

            if abs(Y * Z) > 1e-6:
                raise RuntimeError(
                    "Y and Z cannot be parallel."
                )

            X = (Y ^ Z).normal()

        elif auto == "Y":

            if abs(Z * X) > 1e-6:
                raise RuntimeError(
                    "Z and X cannot be parallel."
                )

            Y = (Z ^ X).normal()

        elif auto == "Z":

            if abs(X * Y) > 1e-6:
                raise RuntimeError(
                    "X and Y cannot be parallel."
                )

            Z = (X ^ Y).normal()

        # When auto == None:
        # Keep all three selected directions.
        # Do not flip any axis.

        # ------------------------------------
        # Orthogonality validation
        # ------------------------------------

        if abs(X * Y) > 1e-6:

            raise RuntimeError(
                "X and Y must be perpendicular."
            )

        if abs(Y * Z) > 1e-6:

            raise RuntimeError(
                "Y and Z must be perpendicular."
            )

        if abs(Z * X) > 1e-6:

            raise RuntimeError(
                "Z and X must be perpendicular."
            )

        determinant = (X ^ Y) * Z

        if abs(abs(determinant) - 1.0) > 1e-6:

            raise RuntimeError(
                "Invalid orientation matrix."
            )

        return X, Y, Z, determinant

    # ========================================
    # 8. UPDATE AXIS UI
    # ========================================

    def axis_changed(self, *_):

        auto = cmds.optionMenuGrp(
            self.auto_axis,
            q=True,
            value=True
        )

        menus = {
            "X": self.x_menu,
            "Y": self.y_menu,
            "Z": self.z_menu
        }

        # IMPORTANT FIX:
        # None enables ALL axis dropdowns.

        for label, menu in menus.items():

            cmds.optionMenuGrp(
                menu,
                e=True,
                enable=(label != auto)
            )

        try:

            X, Y, Z, det = (
                self.get_orientation()
            )

            result = {
                "X": X,
                "Y": Y,
                "Z": Z
            }

            # Update only the automatically
            # calculated axis dropdown.

            if auto != "None":

                vectors = self.get_axis_vectors()

                for label, vector in vectors.items():

                    if vector * result[auto] > 0.99999:

                        cmds.optionMenuGrp(
                            menus[auto],
                            e=True,
                            value=label
                        )

                        break

            allow_mirror = cmds.checkBox(
                self.allow_mirror,
                q=True,
                value=True
            )

            if det > 0:

                message = (
                    "VALID: Right-handed rotation"
                    "\nDeterminant: +1"
                )

                color = (0.18, 0.40, 0.23)

            elif allow_mirror:

                message = (
                    "VALID: Reflected orientation"
                    "\nDeterminant: -1 / Negative scale"
                )

                color = (0.45, 0.32, 0.15)

            else:

                message = (
                    "Selected axes require reflection."
                    "\nEnable Allow mirrored or reverse another axis."
                )

                color = (0.50, 0.20, 0.20)

        except RuntimeError as error:

            message = str(error)
            color = (0.50, 0.20, 0.20)

        cmds.text(
            self.axis_status,
            e=True,
            label=message,
            backgroundColor=color
        )

    # ========================================
    # 9. RESET DEFAULT AXES
    # ========================================

    def reset_axes(self, *_):

        cmds.optionMenuGrp(
            self.auto_axis,
            e=True,
            value="None"
        )

        cmds.optionMenuGrp(
            self.x_menu,
            e=True,
            value="+Right",
            enable=True
        )

        cmds.optionMenuGrp(
            self.y_menu,
            e=True,
            value="+Up",
            enable=True
        )

        cmds.optionMenuGrp(
            self.z_menu,
            e=True,
            value="+Forward",
            enable=True
        )

        cmds.checkBox(
            self.allow_mirror,
            e=True,
            value=False
        )

        self.axis_changed()

    # ========================================
    # 10. VALIDATE HANDEDNESS
    # ========================================

    def validate_orientation(self, data):

        X, Y, Z, det = (
            self.get_orientation(data)
        )

        allow_mirror = cmds.checkBox(
            self.allow_mirror,
            q=True,
            value=True
        )

        if det < 0 and not allow_mirror:

            raise RuntimeError(
                "Selected directions require reflection. "
                "Enable Allow mirrored or reverse another axis."
            )

        return X, Y, Z, det

    # ========================================
    # 11. MATRIX
    # ========================================

    def make_matrix(self, X, Y, Z, pos):

        return [

            X.x, X.y, X.z, 0,

            Y.x, Y.y, Y.z, 0,

            Z.x, Z.y, Z.z, 0,

            pos.x, pos.y, pos.z, 1

        ]

    # ========================================
    # 12. APPLY ORIENTATION
    # ========================================

    def apply_orientation(
            self, X, Y, Z, pos):

        matrix = self.make_matrix(
            X, Y, Z, pos
        )

        # Preserve exact requested matrix.
        # No automatic sign reversal.

        cmds.xform(
            self.zero,
            ws=True,
            matrix=matrix
        )

        # Clean Locator channels.

        cmds.setAttr(
            self.loc + ".translate",
            0, 0, 0,
            type="double3"
        )

        cmds.setAttr(
            self.loc + ".rotate",
            0, 0, 0,
            type="double3"
        )

        cmds.setAttr(
            self.loc + ".scale",
            1, 1, 1,
            type="double3"
        )

        # ------------------------------------
        # Validate actual world-space axes
        # ------------------------------------

        m = cmds.xform(
            self.loc,
            q=True,
            ws=True,
            matrix=True
        )

        actual_x = om.MVector(
            m[0], m[1], m[2]
        ).normal()

        actual_y = om.MVector(
            m[4], m[5], m[6]
        ).normal()

        actual_z = om.MVector(
            m[8], m[9], m[10]
        ).normal()

        if min(
                actual_x * X,
                actual_y * Y,
                actual_z * Z) < 0.99999:

            raise RuntimeError(
                "Actual local axes do not match "
                "the requested directions."
            )

    # ========================================
    # 13. CREATE LOCATOR
    # ========================================

    def create_locator(
            self, name, pos, size, color):

        loc = cmds.spaceLocator(
            name=name
        )[0]

        loc = self.long_name(loc)

        cmds.xform(
            loc,
            ws=True,
            t=self.xyz(pos)
        )

        shape = cmds.listRelatives(
            loc,
            shapes=True,
            fullPath=True
        )[0]

        for channel in ("X", "Y", "Z"):

            cmds.setAttr(
                shape + ".localScale" + channel,
                size
            )

        self.set_color(loc, color)

        return loc

    # ========================================
    # 14. CREATE LINE
    # ========================================

    def create_line(
            self, name, points, color):

        line = cmds.curve(
            name=name,
            degree=1,
            point=[
                self.xyz(p)
                for p in points
            ]
        )

        self.set_color(line, color)

        return self.long_name(line)

    # ========================================
    # 15. CREATE CIRCLE
    # ========================================

    def create_circle(
            self, name, pos,
            radius, normal, color):

        circle = cmds.circle(
            name=name,
            normal=self.xyz(normal),
            radius=radius,
            constructionHistory=False
        )[0]

        cmds.xform(
            circle,
            ws=True,
            t=self.xyz(pos)
        )

        self.set_color(circle, color)

        return self.long_name(circle)

    # ========================================
    # 16. CREATE WIREFRAME SPHERE
    # ========================================

    def create_sphere(
            self, name, pos,
            radius, color):

        group = cmds.group(
            empty=True,
            world=True,
            name=name
        )

        group = self.long_name(group)

        normals = [

            self.data["right"],
            self.data["up"],
            self.data["forward"]

        ]

        for i, n in enumerate(normals):

            circle = self.create_circle(
                name + "_" + str(i + 1),
                pos,
                radius,
                n,
                color
            )

            cmds.parent(circle, group)

        return group

    # ========================================
    # 17. CREATE ALL HELP GEOMETRY
    # ========================================

    def create_helpers(self):

        data = self.data

        name = data["name"]

        A = data["hip"]
        B = data["knee"]
        C = data["ankle"]

        center = data["center"]
        axis = data["axis"]

        forward = data["forward"]
        normal = data["normal"]

        radius = data["radius"]
        total = data["total"]
        size = data["size"]
        pv = data["pv"]

        self.help_grp = cmds.group(
            empty=True,
            world=True,
            name=name + "_PV_HELP_GRP"
        )

        self.help_grp = self.long_name(
            self.help_grp
        )

        helpers = []

        # ------------------------------------
        # RP triangle
        # ------------------------------------

        helpers.append(
            self.create_line(
                name + "_Triangle_HELP",
                [A, B, C, A],
                14
            )
        )

        # ------------------------------------
        # RP polygon plane
        # ------------------------------------

        plane = cmds.polyCreateFacet(
            name=name + "_RP_Plane_HELP",
            point=[
                self.xyz(A),
                self.xyz(B),
                self.xyz(C)
            ],
            constructionHistory=False
        )[0]

        self.set_color(plane, 18)

        cmds.setAttr(
            plane + ".template",
            1
        )

        helpers.append(
            self.long_name(plane)
        )

        # ------------------------------------
        # Hip-Ankle axis
        # ------------------------------------

        helpers.append(
            self.create_line(
                name + "_Axis_HELP",
                [A, C],
                6
            )
        )

        # ------------------------------------
        # Perpendicular radial line
        # ------------------------------------

        helpers.append(
            self.create_line(
                name + "_Radial_HELP",
                [center, B, pv],
                17
            )
        )

        # ------------------------------------
        # RP plane normal
        # ------------------------------------

        helpers.append(
            self.create_line(
                name + "_Normal_HELP",
                [
                    B,
                    B + normal * total * 0.2
                ],
                20
            )
        )

        # ------------------------------------
        # Knee rotation circle
        # ------------------------------------

        helpers.append(
            self.create_circle(
                name + "_KneeOrbit_HELP",
                center,
                radius,
                axis,
                9
            )
        )

        # ------------------------------------
        # Orbit center locator
        # ------------------------------------

        helpers.append(
            self.create_locator(
                name + "_Center_HELP_LOC",
                center,
                size * 0.5,
                16
            )
        )

        # ------------------------------------
        # 90-degree marker
        # ------------------------------------

        marker = min(
            radius * 0.25,
            data["distance"] * 0.04
        )

        helpers.append(
            self.create_line(
                name + "_RightAngle_HELP",
                [

                    center + axis * marker,

                    center
                    + axis * marker
                    + forward * marker,

                    center + forward * marker

                ],
                17
            )
        )

        # ------------------------------------
        # Bone-length spheres
        # ------------------------------------

        if cmds.checkBox(
                self.show_spheres,
                q=True,
                value=True):

            helpers.append(
                self.create_sphere(
                    name + "_HipSphere_HELP",
                    A,
                    data["L1"],
                    6
                )
            )

            helpers.append(
                self.create_sphere(
                    name + "_AnkleSphere_HELP",
                    C,
                    data["L2"],
                    14
                )
            )

        for obj in helpers:

            cmds.parent(
                obj,
                self.help_grp
            )

        # ------------------------------------
        # RGB local axis arrows
        # ------------------------------------

        if cmds.checkBox(
                self.show_axis_help,
                q=True,
                value=True):

            self.create_axis_helpers()

        # ------------------------------------
        # HELP visibility attribute
        # ------------------------------------

        cmds.addAttr(
            self.loc,
            longName="showHelp",
            niceName="Show Help",
            attributeType="bool",
            defaultValue=True,
            keyable=True
        )

        cmds.connectAttr(
            self.loc + ".showHelp",
            self.help_grp + ".visibility",
            force=True
        )

    # ========================================
    # 18. CREATE RGB AXIS HELPERS
    # ========================================

    def create_axis_helpers(self):

        if self.axis_help_grp:

            if cmds.objExists(
                    self.axis_help_grp):

                cmds.delete(
                    self.axis_help_grp
                )

        name = self.data["name"]

        self.axis_help_grp = cmds.group(
            empty=True,
            name=name + "_PV_Axis_HELP_GRP",
            parent=self.help_grp
        )

        self.axis_help_grp = self.long_name(
            self.axis_help_grp
        )

        # Read actual Locator world matrix.

        m = cmds.xform(
            self.loc,
            q=True,
            ws=True,
            matrix=True
        )

        X = om.MVector(
            m[0], m[1], m[2]
        ).normal()

        Y = om.MVector(
            m[4], m[5], m[6]
        ).normal()

        Z = om.MVector(
            m[8], m[9], m[10]
        ).normal()

        pos = self.get_pos(self.loc)

        length = self.data["size"] * 3.0

        axes = [

            ("X", X, Y, 13),
            ("Y", Y, Z, 14),
            ("Z", Z, X, 6)

        ]

        for label, vector, side, color in axes:

            end = pos + vector * length

            arrow_base = (
                end - vector * length * 0.2
            )

            arrow_left = (
                arrow_base
                + side * length * 0.08
            )

            arrow_right = (
                arrow_base
                - side * length * 0.08
            )

            arrow = self.create_line(
                name + "_PV_" + label + "_HELP",
                [

                    pos,
                    end,
                    arrow_left,
                    end,
                    arrow_right

                ],
                color
            )

            cmds.parent(
                arrow,
                self.axis_help_grp
            )

    # ========================================
    # 19. CREATE PV LOCATOR
    # ========================================

    def create_pv(self, *_):

        if not self.joints:

            if not self.load_joints():
                return

        if not all(
                cmds.objExists(j)
                for j in self.joints):

            cmds.warning(
                "Loaded joints no longer exist."
            )

            return

        try:

            data = self.calculate_geometry()

            X, Y, Z, det = (
                self.validate_orientation(data)
            )

        except RuntimeError as error:

            cmds.warning(str(error))
            return

        self.data = data

        self.help_grp = None
        self.axis_help_grp = None

        name = data["name"]

        cmds.undoInfo(
            openChunk=True,
            chunkName="Create Precise PV V6"
        )

        failed = False

        try:

            # Native Maya locator.

            self.loc = self.create_locator(
                name + "_PV_LOC",
                om.MVector(0, 0, 0),
                data["size"],
                17
            )

            # ZERO group.

            self.zero = cmds.group(
                self.loc,
                world=True,
                name=name + "_PV_ZERO"
            )

            self.zero = self.long_name(
                self.zero
            )

            # Refresh Locator full path.

            self.loc = cmds.listRelatives(
                self.zero,
                children=True,
                type="transform",
                fullPath=True
            )[0]

            # Apply selected axis directions.

            self.apply_orientation(
                X, Y, Z, data["pv"]
            )

            # Create all optional helpers.

            if cmds.checkBox(
                    self.show_help,
                    q=True,
                    value=True):

                self.create_helpers()

            cmds.select(
                self.loc,
                replace=True
            )

            self.print_validation(
                X, Y, Z, det
            )

        except Exception as error:

            failed = True
            cmds.warning(str(error))

        finally:

            cmds.undoInfo(
                closeChunk=True
            )

        if failed:

            cmds.undo()

            self.loc = None
            self.zero = None
            self.help_grp = None
            self.axis_help_grp = None

            return

        cmds.inViewMessage(
            amg="Precise PV Locator created.",
            pos="midCenter",
            fade=True
        )

    # ========================================
    # 20. UPDATE EXISTING PV ORIENTATION
    # ========================================

    def update_orientation(self, *_):

        if not self.loc or not self.zero:

            cmds.warning(
                "Create a PV Locator first."
            )

            return

        if not cmds.objExists(self.loc):

            cmds.warning(
                "PV Locator does not exist."
            )

            return

        if not cmds.objExists(self.zero):

            cmds.warning(
                "PV ZERO group does not exist."
            )

            return

        # Protect animated / connected channels.

        for node in (self.loc, self.zero):

            for channel in (

                "tx", "ty", "tz",
                "rx", "ry", "rz",
                "sx", "sy", "sz"

            ):

                attr = node + "." + channel

                if not cmds.getAttr(
                        attr,
                        settable=True):

                    cmds.warning(
                        "Cannot safely update: " + attr
                    )

                    return

                connections = cmds.listConnections(
                    attr,
                    source=True,
                    destination=False
                ) or []

                if connections:

                    cmds.warning(
                        "Connected channel: " + attr
                    )

                    return

        try:

            X, Y, Z, det = (
                self.validate_orientation(
                    self.data
                )
            )

        except RuntimeError as error:

            cmds.warning(str(error))
            return

        cmds.undoInfo(
            openChunk=True,
            chunkName="Update PV Orientation"
        )

        failed = False

        try:

            # Preserve current world position.

            current_pos = self.get_pos(
                self.loc
            )

            self.apply_orientation(
                X, Y, Z, current_pos
            )

            # Refresh RGB axis helpers.

            if self.help_grp:

                if cmds.objExists(
                        self.help_grp):

                    if cmds.checkBox(
                            self.show_axis_help,
                            q=True,
                            value=True):

                        self.create_axis_helpers()

                    elif self.axis_help_grp:

                        if cmds.objExists(
                                self.axis_help_grp):

                            cmds.delete(
                                self.axis_help_grp
                            )

                        self.axis_help_grp = None

            cmds.select(
                self.loc,
                replace=True
            )

            self.print_validation(
                X, Y, Z, det
            )

        except Exception as error:

            failed = True
            cmds.warning(str(error))

        finally:

            cmds.undoInfo(
                closeChunk=True
            )

        if failed:

            cmds.undo()
            return

        cmds.inViewMessage(
            amg="PV orientation updated.",
            pos="midCenter",
            fade=True
        )

    # ========================================
    # 21. SELECT PV LOCATOR
    # ========================================

    def select_pv(self, *_):

        if self.loc and cmds.objExists(self.loc):

            cmds.select(
                self.loc,
                replace=True
            )

        else:

            cmds.warning(
                "No PV Locator available."
            )

    # ========================================
    # 22. TOGGLE HELP VISIBILITY
    # ========================================

    def toggle_help(self, *_):

        if not self.loc:

            cmds.warning(
                "Create a PV first."
            )

            return

        attr = self.loc + ".showHelp"

        if not cmds.objExists(attr):

            cmds.warning(
                "HELP geometry was not created."
            )

            return

        current = cmds.getAttr(attr)

        cmds.setAttr(
            attr,
            not current
        )

    # ========================================
    # 23. VALIDATION
    # ========================================

    def print_validation(
            self, target_x,
            target_y, target_z,
            requested_det):

        data = self.data

        pos = self.get_pos(
            self.loc
        )

        m = cmds.xform(
            self.loc,
            q=True,
            ws=True,
            matrix=True
        )

        X = om.MVector(
            m[0], m[1], m[2]
        ).normal()

        Y = om.MVector(
            m[4], m[5], m[6]
        ).normal()

        Z = om.MVector(
            m[8], m[9], m[10]
        ).normal()

        actual_det = (X ^ Y) * Z

        plane_error = abs(
            (pos - data["hip"])
            * data["normal"]
        )

        radial = pos - data["center"]

        if radial.length() > 1e-8:

            perpendicular_error = abs(
                radial.normal()
                * data["axis"]
            )

        else:

            perpendicular_error = float("inf")

        print("\n================================")
        print("PRECISE PV VALIDATION V6")
        print("================================")

        print("PV Locator:", self.loc)
        print("ZERO Group:", self.zero)

        print("--------------------------------")
        print("ACTUAL LOCAL AXES")
        print("--------------------------------")

        print("X:", self.xyz(X))
        print("Y:", self.xyz(Y))
        print("Z:", self.xyz(Z))

        print("--------------------------------")
        print("AXIS MATCH")
        print("--------------------------------")

        print("X Match:", X * target_x)
        print("Y Match:", Y * target_y)
        print("Z Match:", Z * target_z)

        print("Requested Det:", requested_det)
        print("Actual Det:", actual_det)

        print("--------------------------------")
        print("GEOMETRY VALIDATION")
        print("--------------------------------")

        print("RP Plane Error:", plane_error)

        print(
            "Perpendicular Error:",
            perpendicular_error
        )

        print(
            "Knee Orbit Radius:",
            data["radius"]
        )

        print("--------------------------------")
        print("TRANSFORM VALIDATION")
        print("--------------------------------")

        print(
            "Locator Translate:",
            cmds.getAttr(
                self.loc + ".translate"
            )
        )

        print(
            "Locator Rotate:",
            cmds.getAttr(
                self.loc + ".rotate"
            )
        )

        print(
            "Locator Scale:",
            cmds.getAttr(
                self.loc + ".scale"
            )
        )

        print(
            "ZERO Group Scale:",
            cmds.getAttr(
                self.zero + ".scale"
            )
        )

        print("================================\n")


# ============================================
# RUN UI
# ============================================

pv_creator_ui = PrecisePVCreator()
