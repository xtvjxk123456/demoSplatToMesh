"""East hall door, storage door and picture. Measurements: work/spec_batch2.json."""
import json
from math import cos, pi, sin
from pathlib import Path

import bpy
import scene_helpers
from _detail import bevel, face_uv, pbr
from _geom import boxes, mesh_from

import materials
import seams

X = seams.EAST_WALL_X
T = 0.045          # 门板厚度
Y0, Y1 = seams.EAST_DOOR_Y
Z0, Z1 = seams.EAST_DOOR_Z
G0, G1 = seams.EAST_DOOR_GLASS_Z


def _curtain(col, zone, y0, y1, z_top):
    # 两张观察图可见垂褶，保留已定宽度和前后边界。褶数和布纹是近似。
    verts, faces = [], []
    cols, rows = 64, 12
    for j in range(rows + 1):
        v = j / rows
        for i in range(cols + 1):
            u = i / cols
            phase = 2 * pi * (7 * u + 0.14 * sin(4 * pi * u) * (1 - v))
            x = X - 0.085 + (0.008 + 0.005 * v) * cos(phase)
            bottom = 0.103 + 0.008 * (1 - cos(phase + .4))
            y, z = y0 + u * (y1 - y0), bottom + v * (z_top - bottom)
            # 底部布面随两只靠垫向门内收，保留上半段的垂褶。
            t = max(0.0, min(1.0, (.625 - z) / .32))
            x += .080 * t*t * (3 - 2*t)
            verts.append((x, y, z))
            if i and j:
                k = j * (cols + 1) + i
                faces.append((k - cols - 2, k - 1, k, k - cols - 1))
    cloth = face_uv(mesh_from("East_DoorCurtain", verts, faces,
                              pbr("fabric.curtain_beige", "cloth", 0.22), col, zone))
    for face in cloth.data.polygons:
        face.use_smooth = True
    thickness = cloth.modifiers.new("Folded fabric thickness", "SOLIDIFY")
    thickness.thickness = 0.0016
    thickness.offset = 0.0


def _picture_print(name, image_key, col, zone, x, y0, y1, z0, z1):
    path = Path(__file__).resolve().parents[1] / "data/detail_decals" / f"{image_key}.png"
    if not path.is_file():
        raise FileNotFoundError(f"Run tools/extract_playroom_decals.py using s2m310: {path}")
    mat = scene_helpers.make_pbr_material(f"print.{image_key}", (0.12, 0.12, 0.12), roughness=0.72)
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    mat.node_tree.links.new(tex.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    verts = [(x, y, z) for y, z in ((y1, z0), (y0, z0), (y0, z1), (y1, z1))]
    picture = mesh_from(name, verts, [(0, 1, 2, 3)], mat, col, zone)
    uv = picture.data.uv_layers.new(name="UVMap").data
    for loop in picture.data.loops:
        uv[loop.index].uv = ((0, 0), (1, 0), (1, 1), (0, 1))[loop.vertex_index]


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("east_wall")
    zone = scene_helpers.make_zone_root("east_wall", col, cfg, "east_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")
    mat_glass = materials.get("plastic.white_gloss")

    # 1) 门扇：亮窗以下；退到墙厚里，房间一侧留出洞口进深
    boxes("East_Door", [
        ((X + 0.035, Y0 + 0.02, Z0), (X + T - 0.005, Y1 - 0.02, G0 - 0.03)),
    ], mat_door, col, zone)

    # 2) 亮窗玻璃 + 框
    boxes("East_DoorGlass", [
        ((X + 0.042, Y0 + 0.04, G0), (X + 0.050, Y1 - 0.04, G1)),
    ], mat_glass, col, zone)
    boxes("East_DoorGlassFrame", [
        ((X + 0.030, Y0 + 0.02, G0 - 0.06), (X + T - 0.005, Y1 - 0.02, G0)),
        ((X + 0.030, Y0 + 0.02, G1 - 0.04), (X + T - 0.005, Y1 - 0.02, G1 - 0.01)),
        ((X + 0.030, Y0 + 0.02, G0 - 0.06), (X + T - 0.005, Y0 + 0.06, G1 - 0.005)),
        ((X + 0.030, Y1 - 0.06, G0 - 0.06), (X + T - 0.005, Y1 - 0.02, G1 - 0.005)),
    ], mat_door, col, zone)

    # ref_north_door / ref_overview_nw curtain edges, projected to local x=1.71.
    curtain_y0, curtain_y1, curtain_top = 0.63, 1.49, 2.04
    _curtain(col, zone, curtain_y0, curtain_y1, curtain_top)

    # Outer edges meet the skirting. Inner edges use the shell opening.
    cy0, cy1 = seams.EAST_DOOR_CASING_Y
    casing_back = X - 0.002
    hall_face, hall_back = X - 0.004, X - 0.002  # 2 mm finish + 2 mm BVH clearance
    casing_top = 2.44  # ref_overview_nw south top and ref_north_door stepped header
    boxes("East_DoorArchitrave", [
        ((hall_face, cy0, Z0), (hall_back, Y0, Z1)),
        ((hall_face, Y1, Z0), (hall_back, cy1, Z1)),
        ((hall_face, cy0, Z1), (hall_back, cy1, casing_top)),
    ], mat_door, col, zone)

    sy0, sy1 = seams.EAST_STORAGE_DOOR_Y
    leaf_top = 1.91  # ref_east_window / ref_south_shelves / ref_overview_nw on local x=1.71
    leaf_x = X + seams.WALL_T - T
    gap = 0.002  # Assembly clearance.
    boxes("East_StorageDoor", [
        ((leaf_x, sy0 + gap, Z0), (X + seams.WALL_T, sy1 - gap, leaf_top)),
    ], mat_door, col, zone)

    storage_top = seams.EAST_STORAGE_DOOR_TOP_Z
    north_trim = seams.EAST_STORAGE_CASING_Y
    boxes("East_StorageDoorArchitrave", [
        ((casing_back, sy1, Z0), (X, north_trim, storage_top)),
        ((X, sy0, leaf_top), (leaf_x, sy1, storage_top)),
    ], mat_door, col, zone)

    # Recessed pull silhouette from ref_east_window, checked in ref_overview_nw.
    handle_y, handle_z = -1.015, 1.04
    boxes("East_StorageDoorHandle", [
        ((leaf_x - 0.002, handle_y - 0.017, handle_z - 0.055),
         (leaf_x, handle_y + 0.017, handle_z + 0.055)),
    ], materials.get("metal.hardware_satin"), col, zone)

    # Five-view fit of the upper frame, constrained to the existing wall.
    spec = Path(__file__).resolve().parents[1] / "work/east_picture_alignment.json"
    pictures = json.loads(spec.read_text(encoding="utf8"))["frames"]
    upper_x, py0, py1, pz0, pz1 = pictures["upper"]["wall_mount_local_xyzz_m"]
    frame_edge = 0.005
    # 深色框体和已量四角的相片。墙安装位置沿用现有标定。
    frame = boxes("East_StoragePictureFrame", [
        ((upper_x, py0, pz0), (X, py1, pz1)),
    ], materials.get("plastic.black_matte"), col, zone)
    bevel(frame, 0.0015)
    _picture_print("East_StoragePictureFace", "storage_picture", col, zone, upper_x - 0.0003, py0 + frame_edge, py1 - frame_edge,
                   pz0 + frame_edge, pz1 - frame_edge)

    # Use the measured frame face with its back attached to the corrected plaster.
    px, y0, y1, z0, z1 = pictures["lower"]["unconstrained_local_xyzz_m"]
    mat = materials.get("plastic.black_matte")
    frame = boxes("East_LowerPictureFrame", [((px, y0, z0), (seams.EAST_ART_CENTER_X, y1, z1))], mat, col, zone)
    bevel(frame, 0.0013)
    _picture_print("East_LowerPictureFace", "east_lower_picture", col, zone, px - 0.0004,
                   y0 + .004, y1 - .004, z0 + .004, z1 - .004)

    return zone
