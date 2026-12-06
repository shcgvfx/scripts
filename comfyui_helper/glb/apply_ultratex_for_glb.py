
import maya.cmds as cmds
import maya.api.OpenMaya as om
import os
import json
import struct

GLB_PATH = r"G:\StabilityMatrix-win-x64\Data\Packages\ComfyUI\output\ultratex\PixelArtistry_Direct3D_02_AMD_00007_.glb"

# ==========================================
# 1. Read GLB
# ==========================================

gltf = None
binary = None

with open(GLB_PATH, "rb") as f:
    magic, version, total = struct.unpack(
        "<4sII", f.read(12)
    )

    if magic != b"glTF" or version != 2:
        raise RuntimeError("Invalid GLB")

    while f.tell() < total:
        length, chunk_type = struct.unpack(
            "<II", f.read(8)
        )

        chunk = f.read(length)

        if chunk_type == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8"))

        elif chunk_type == 0x004E4942:
            binary = chunk

if gltf is None or binary is None:
    raise RuntimeError("GLB data missing")

# ==========================================
# 2. Accessor Reader
# ==========================================

FORMATS = {
    5120: "b",
    5121: "B",
    5122: "h",
    5123: "H",
    5125: "I",
    5126: "f"
}

COMPONENTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4
}

def read_accessor(index):

    acc = gltf["accessors"][index]

    if "sparse" in acc:
        raise RuntimeError("Sparse accessor unsupported")

    view = gltf["bufferViews"][acc["bufferView"]]

    fmt = FORMATS[acc["componentType"]]
    count = COMPONENTS[acc["type"]]

    size = struct.calcsize("<" + fmt * count)

    stride = view.get("byteStride", size)

    start = (
        view.get("byteOffset", 0)
        + acc.get("byteOffset", 0)
    )

    result = []

    for i in range(acc["count"]):

        values = struct.unpack_from(
            "<" + fmt * count,
            binary,
            start + i * stride
        )

        if acc.get("normalized", False):
            divisors = {
                5120: 127.0,
                5121: 255.0,
                5122: 32767.0,
                5123: 65535.0
            }

            div = divisors.get(acc["componentType"])

            if div:
                values = tuple(
                    max(-1.0, v / div) for v in values
                )

        result.append(values)

    return result

# ==========================================
# 3. Output Directory
# ==========================================

output_dir = os.path.splitext(GLB_PATH)[0] + "_Maya"
os.makedirs(output_dir, exist_ok=True)

# ==========================================
# 4. Create Mesh
# ==========================================

root = cmds.group(empty=True, name="UltraTex_Imported_GRP")

created = []

for mesh_id, mesh in enumerate(gltf["meshes"]):

    for prim_id, prim in enumerate(mesh["primitives"]):

        if prim.get("mode", 4) != 4:
            raise RuntimeError("Only triangles supported")

        attrs = prim["attributes"]

        positions = read_accessor(attrs["POSITION"])
        uv_data = read_accessor(attrs["TEXCOORD_0"])

        if "indices" in prim:
            indices = [
                int(x[0])
                for x in read_accessor(prim["indices"])
            ]
        else:
            indices = list(range(len(positions)))

        if len(indices) % 3:
            raise RuntimeError("Invalid triangle indices")

        if len(positions) != len(uv_data):
            raise RuntimeError("UV count mismatch")

        points = om.MPointArray()

        for x, y, z in positions:
            points.append(om.MPoint(x, y, z))

        face_counts = [3] * (len(indices) // 3)

        mesh_fn = om.MFnMesh()

        mesh_fn.create(
            points,
            face_counts,
            indices
        )

        shape = mesh_fn.fullPathName()

        transform = cmds.listRelatives(
            shape, parent=True, fullPath=True
        )[0]

        transform = cmds.rename(
            transform,
            "UltraTex_Mesh_%d_%d" % (mesh_id, prim_id)
        )

        # ==================================
        # 5. Restore Original UV
        # ==================================

        u_values = om.MFloatArray()
        v_values = om.MFloatArray()

        for u, v in uv_data:
            u_values.append(float(u))
            v_values.append(float(1.0 - v))

        mesh_fn.setUVs(
            u_values,
            v_values,
            "map1"
        )

        mesh_fn.assignUVs(
            face_counts,
            indices,
            "map1"
        )

        # Restore vertex normals

        if "NORMAL" in attrs:

            normals = read_accessor(attrs["NORMAL"])

            normal_array = om.MVectorArray()

            for nx, ny, nz in normals:
                normal_array.append(
                    om.MVector(nx, ny, nz)
                )

            mesh_fn.setVertexNormals(
                normal_array,
                list(range(len(normals)))
            )

        mesh_fn.updateSurface()

        # ==================================
        # 6. Extract Base Color Texture
        # ==================================

        material = gltf["materials"][prim["material"]]

        pbr = material["pbrMetallicRoughness"]

        tex_index = pbr["baseColorTexture"]["index"]

        image_index = gltf["textures"][tex_index]["source"]

        image = gltf["images"][image_index]

        view = gltf["bufferViews"][image["bufferView"]]

        start = view.get("byteOffset", 0)
        end = start + view["byteLength"]

        image_data = binary[start:end]

        if image_data.startswith(b"\x89PNG"):
            ext = ".png"
        elif image_data.startswith(b"\xff\xd8"):
            ext = ".jpg"
        else:
            raise RuntimeError("Unsupported image format")

        texture_path = os.path.join(
            output_dir,
            "BaseColor_%d" % image_index + ext
        )

        with open(texture_path, "wb") as f:
            f.write(image_data)

        # ==================================
        # 7. Maya Standard Surface
        # ==================================

        mat = cmds.shadingNode(
            "standardSurface",
            asShader=True,
            name="UltraTex_MAT"
        )

        sg = cmds.sets(
            renderable=True,
            noSurfaceShader=True,
            empty=True,
            name="UltraTex_SG"
        )

        cmds.connectAttr(
            mat + ".outColor",
            sg + ".surfaceShader",
            force=True
        )

        cmds.setAttr(mat + ".base", 1.0)

        cmds.setAttr(
            mat + ".metalness",
            pbr.get("metallicFactor", 0.0)
        )

        cmds.setAttr(
            mat + ".specularRoughness",
            pbr.get("roughnessFactor", 0.7)
        )

        tex = cmds.shadingNode(
            "file",
            asTexture=True,
            name="UltraTex_BaseColor"
        )

        cmds.setAttr(
            tex + ".fileTextureName",
            texture_path.replace("\\", "/"),
            type="string"
        )

        uv_node = cmds.shadingNode(
            "place2dTexture",
            asUtility=True
        )

        for attr in [
            "coverage", "translateFrame",
            "rotateFrame", "mirrorU", "mirrorV",
            "stagger", "wrapU", "wrapV",
            "repeatUV", "offset", "rotateUV",
            "noiseUV", "vertexUvOne",
            "vertexUvTwo", "vertexUvThree",
            "vertexCameraOne"
        ]:
            cmds.connectAttr(
                uv_node + "." + attr,
                tex + "." + attr,
                force=True
            )

        cmds.connectAttr(
            uv_node + ".outUV",
            tex + ".uvCoord",
            force=True
        )

        cmds.connectAttr(
            uv_node + ".outUvFilterSize",
            tex + ".uvFilterSize",
            force=True
        )

        cmds.connectAttr(
            tex + ".outColor",
            mat + ".baseColor",
            force=True
        )

        cmds.sets(
            transform,
            edit=True,
            forceElement=sg
        )

        cmds.parent(transform, root)

        created.append(transform)

        print("Mesh:", transform)
        print("Vertices:", len(positions))
        print("Faces:", len(face_counts))
        print("UVs:", len(uv_data))
        print("Texture:", texture_path)

# ==========================================
# 8. Viewport
# ==========================================

for panel in cmds.getPanel(type="modelPanel"):

    cmds.modelEditor(
        panel,
        edit=True,
        displayAppearance="smoothShaded",
        displayTextures=True,
        useDefaultMaterial=False,
        displayLights="default"
    )

cmds.select(root)
cmds.refresh(force=True)

print("=" * 60)
print("GLB IMPORT COMPLETE")
print("Geometry + UV + Texture + Material")
print("=" * 60)
