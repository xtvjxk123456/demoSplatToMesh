"""shell：地板、天花（上层木地板底面，带楼梯口）、四面墙、南半边跌级吊顶、楼梯间。

2026-12-03 按 A1 实测重排：
- 房间地板 x[-2.177,1.71] y[-1.69,1.72]；-Y 侧 x[-1.05,0.40] 段是楼梯间凹位（延伸到 y=-2.46）
- 天花在楼梯上方开口 x[-0.20,0.45] y[-1.69,-1.45]
- 南墙只存在于 x≥0.40（x<0.40 是楼梯与楼梯间），西墙在 y[-1.70,-1.30] 有通走廊的门洞
- 南半边有跌级吊顶：z=2.45，前缘 y=-0.76（参考图门上方那条白带）

墙位一律取 seams.*，这里不再写死数值（曾因写死 -2.16/1.76/-1.76/1.78 与 seams 差 4~8cm，
导致每个贴墙件都浮空）。
"""
import json
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from _detail import face_uv, pbr
from _geom import mesh_from

import materials
import scene_helpers
import seams
from south_wall import DOOR_PROFILE

X0, X1 = seams.WEST_WALL_X, seams.EAST_WALL_X
Y0, Y1 = seams.SOUTH_WALL_Y, seams.NORTH_WALL_Y
Z0, Z1 = seams.FLOOR_Z, seams.CEILING_Z
T = seams.WALL_T

# 楼梯间凹位（-Y 侧）
RX0, RX1 = seams.STAIR_X0, seams.STAIR_X1
RY0, RY1 = seams.STAIR_Y0 - T, Y0

# 天花洞口
HX0, HX1 = seams.STAIR_HOLE_X
HY0, HY1 = seams.STAIR_HOLE_Y

# 西墙门洞
WY0, WY1 = seams.WEST_OPENING_Y
WZ0, WZ1 = seams.WEST_OPENING_Z

# work/spec_trim.json: south_desk + overview_nw, upper-edge rays and bead relief.
SKIRT_TOP, SKIRT_T = 0.188, 0.015
# work/spec_trim.json: north_stairs + overview_se, lower lip and z=2.714 ceiling rays.
CORNICE_BOTTOM, CORNICE_T = 2.625, 0.132


def _mesh_box(name, boxes, mat, col, parent):
    """把一组 (mn, mx) 盒体合成一个网格对象（box 之间不共享面）。"""
    verts, faces = [], []
    for mn, mx in boxes:
        b = len(verts)
        verts += [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]),
                  (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                  (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]),
                  (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
        faces += [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)]
        faces += [(b + 0, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7)]

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    obj.parent = parent
    return obj


def _floor_material():
    mat = pbr("paint.floor_light", "wood", 0.041, color=(0.43, 0.21, 0.005))
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Specular IOR Level"].default_value = 0.31
    # ref_west_corner 与 ref_overview_se 射线交地板后，西侧板缝约隔 0.14 m。
    # 可见纵缝相对 +Y 偏约 2.7°。接头及遮挡下的排布依样近似。
    uv = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeVectorRotate")
    mapping.rotation_type = "Z_AXIS"
    mapping.inputs["Angle"].default_value = 1.618
    tree.links.new(uv.outputs["UV"], mapping.inputs["Vector"])
    offset = tree.nodes.new("ShaderNodeVectorMath")
    offset.operation = "ADD"
    offset.inputs[1].default_value = (0.0, 1.437, 0.0)
    tree.links.new(mapping.outputs[0], offset.inputs[0])

    rows = tree.nodes.new("ShaderNodeTexBrick")
    rows.inputs["Scale"].default_value = 1.0
    rows.inputs["Brick Width"].default_value = 0.82
    rows.inputs["Row Height"].default_value = 0.141
    rows.inputs["Mortar Size"].default_value = 0.0017
    rows.inputs["Mortar Smooth"].default_value = 0.0014
    rows.inputs["Color1"].default_value = (0.79, 0.72, 0.65, 1.0)
    rows.inputs["Color2"].default_value = (1.13, 1.12, 1.05, 1.0)
    rows.inputs["Mortar"].default_value = (0.43, 0.38, 0.33, 1.0)
    rows.offset = 0.37
    rows.offset_frequency = 1
    tree.links.new(offset.outputs["Vector"], rows.inputs["Vector"])
    tint = tree.nodes.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tree.links.new(bsdf.inputs["Base Color"].links[0].from_socket, tint.inputs[1])
    tree.links.new(rows.outputs["Color"], tint.inputs[2])
    # 多视角一致的木结和旧木纹投影到已有实测地板坐标。
    scene_dir = Path(__file__).resolve().parents[1]
    spec = json.loads((scene_dir / "work/floor_grain.json").read_text(encoding="utf8"))
    x0, y0, x1, y1 = spec["bounds_local_m"]
    mapping = tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (-x0/(x1-x0), -y0/(y1-y0), 0)
    mapping.inputs["Scale"].default_value = (1/(x1-x0), 1/(y1-y0), 1)
    tree.links.new(uv.outputs["UV"], mapping.inputs["Vector"])
    capture = tree.nodes.new("ShaderNodeTexImage")
    capture.image = bpy.data.images.load(str(scene_dir / "data/detail_decals/floor_grain.png"), check_existing=True)
    capture.image.colorspace_settings.name = "Non-Color"
    capture.image.alpha_mode = "CHANNEL_PACKED"
    capture.extension = "CLIP"
    tree.links.new(mapping.outputs["Vector"], capture.inputs["Vector"])
    grain = tree.nodes.new("ShaderNodeMixRGB")
    grain.blend_type = "MULTIPLY"
    grain.inputs[0].default_value = 1
    grain.inputs[2].default_value = (.43*1.4, .21*1.4, .005*1.4, 1)
    tree.links.new(capture.outputs["Color"], grain.inputs[1])
    composite = tree.nodes.new("ShaderNodeMixRGB")
    tree.links.new(capture.outputs["Alpha"], composite.inputs[0])
    tree.links.new(tint.outputs[0], composite.inputs[1])
    tree.links.new(grain.outputs[0], composite.inputs[2])
    tree.links.new(composite.outputs[0], bsdf.inputs["Base Color"])
    return mat


def _wall_decals(wall, key, spec):
    # 使用房间本地米制坐标布置贴花，仅应用于朝室内的墙面。
    texture_dir = Path(__file__).resolve().parents[1] / "data/detail_decals"
    path = texture_dir / f"{key}.png"
    if not path.is_file():
        raise FileNotFoundError(f"Run tools/extract_playroom_decals.py using s2m310: {path}")
    mat = wall.data.materials[0].copy()
    mat.name = f"paint.wall_matte.{key}_decals"
    wall.data.materials.append(mat)
    fixed_axis = spec["fixed_axis"]
    normal_sign = spec.get("normal_sign", -1)
    u0, u1, z0, z1 = spec["atlas_rect_m"]
    uv = wall.data.uv_layers.new(name="WallDecal").data
    for face in wall.data.polygons:
        on_plane = abs(face.center[fixed_axis] - spec["plane_m"]) < 1e-5
        if key == "east" and seams.EAST_STORAGE_DOOR_Y[1] < face.center.y < seams.EAST_DOOR_Y[0]:
            on_plane = True
        if normal_sign * face.normal[fixed_axis] < .9 or not on_plane:
            continue
        face.material_index = 1
        for i in face.loop_indices:
            co = wall.data.vertices[wall.data.loops[i].vertex_index].co
            uv[i].uv = ((co[1 - fixed_axis] - u0) / (u1 - u0), (co.z - z0) / (z1 - z0))
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    tex.extension = "CLIP"
    uv_input = nt.nodes.new("ShaderNodeUVMap")
    uv_input.uv_map = "WallDecal"
    nt.links.new(uv_input.outputs["UV"], tex.inputs["Vector"])
    bsdf = nt.nodes.get("Principled BSDF")
    mix = nt.nodes.new("ShaderNodeMixRGB")
    paint = "paint.wall_west" if key == "west" else "paint.wall_north_east"
    mix.inputs[1].default_value = (*materials.MATERIALS[paint]["color"], 1.0)
    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
    nt.links.new(tex.outputs["Color"], mix.inputs[2])
    nt.links.new(mix.outputs[0], bsdf.inputs["Base Color"])


def _ceiling_boxes():
    """天花减楼梯口：按洞口把整块板拆成 3 块（西 / 东 / 洞南侧）。"""
    return [
        ((X0, Y0, Z1), (HX0, Y1, Z1 + T)),           # 洞口以西整条
        ((HX1, Y0, Z1), (X1, Y1, Z1 + T)),           # 洞口以东整条
        ((HX0, HY1, Z1), (HX1, Y1, Z1 + T)),         # 洞口南侧（往房间内侧）
    ]


def _west_wall_boxes():
    """西墙：门洞两侧 + 门洞上方过梁。墙在房间外侧（X0-T..X0），
    和北/东墙一致；之前写成 X0..X0+T 会吃掉贴墙的衣柜和婴儿车。"""
    walls = [
        ((X0 - T, WY1, Z0), (X0, Y1, Z1)),                    # 洞口以北整段
        ((X0 - T, WY0, WZ1), (X0, WY1, Z1)),                  # 门洞上方过梁
    ]
    if WY0 > Y0:
        walls.append(((X0 - T, Y0, Z0), (X0, WY0, Z1)))       # 洞口以南的窄条
    return walls


def _append_prism(mesh, outline, z0, z1):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bottom, top = [[bm.verts.new((x, y, z)) for x, y in outline] for z in (z0, z1)]
    bm.faces.new(bottom[::-1])
    bm.faces.new(top)
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((bottom[i], bottom[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()


def _cornice(col, zone, mat):
    """Sweep a splayed profile with mitered ends at the closed corners."""
    t = CORNICE_T
    runs = [
        ((X0, Y1), (X1, Y1), (X0 + t, Y1 - t), (X1 - t, Y1 - t)),
        ((X0, Y0), (X0, Y1), (X0 + t, Y0), (X0 + t, Y1 - t)),
        # HY0=Y0; start at HX1 to leave the ceiling opening clear.
        ((HX1, Y0), (X1, Y0), (HX1, Y0 + t), (X1 - t, Y0 + t)),
    ]
    east = [(Y0, X1), *seams.EAST_ART_WALL_PROFILE, (Y1, X1)]
    inset = [(x - t, max(Y0 + t, min(y, Y1 - t))) for y, x in east]
    runs.extend(((xa, ya), (xb, yb), a, b)
                for ((ya, xa), (yb, xb)), (a, b) in zip(zip(east, east[1:]), zip(inset, inset[1:])))
    verts, faces = [], []
    for a, b, front_a, front_b in runs:
        i = len(verts)
        verts += [(*a, CORNICE_BOTTOM), (*a, Z1), (*front_a, Z1),
                  (*b, CORNICE_BOTTOM), (*b, Z1), (*front_b, Z1)]
        faces += [tuple(i + n for n in f) for f in
                  ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))]
    return mesh_from("Shell_Cornice", verts, faces, mat, col, zone)


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("shell")
    zone = scene_helpers.make_zone_root("shell", col, cfg, "shell", parent=root)

    # Round 52 fits the area lights on six views and validates on two held-out views.
    fills = (
        ("Shell_RoomFill", (-0.20, 0.01, 2.614), (0, 0, -1), (2.94, 2.565), 58.56, (1, .5654, .2801)),
        ("Shell_CeilingBounce", (-.35, -.12, 2.19), (0, 0, 1), (2.52, 2.03), 2.66, (1, 1, .26)),
        ("Shell_EastBounce", (-.30, -.18, 1.91), (1, .15, .26), (1.74, .77), 4.64, (1, 1, .26)),
        ("Shell_NorthBounce", (-.35, -.30, 1.91), (.04, 1, .23), (1.88, .77), 12.47, (1, .48, .4592)),
        ("Shell_WestBounce", (.42, .05, 1.93), (-1, .12, .22), (1.68, .77), 4.79, (1, .6389, .26)),
    )
    for name, position, direction, size, power, color in fills:
        light = bpy.data.lights.new(name, "AREA")
        light.shape = "RECTANGLE"
        light.size, light.size_y = size
        light.energy = power
        light.color = color
        fill = bpy.data.objects.new(name, light)
        col.objects.link(fill)
        fill.parent = zone
        fill.location = position
        fill.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()

    mat_floor = _floor_material()
    mat_ceil = materials.get("paint.ceiling_white")
    mat_wall = materials.get("paint.wall_matte")
    mat_wall_south = materials.get("paint.wall_south")
    mat_wall_west = materials.get("paint.wall_west")

    # 地板：主房间 + 楼梯间凹位
    floor = _mesh_box("Shell_Floor", [
        ((X0, Y0, Z0 - T), (X1, Y1, Z0)),
        ((RX0, RY0, Z0 - T), (RX1, RY1, Z0)),
    ], mat_floor, col, zone)
    face_uv(floor, grain=1)

    # 天花（= 上层木地板底面），带楼梯口
    _mesh_box("Shell_Ceiling", _ceiling_boxes(), mat_ceil, col, zone)

    # 南半边跌级吊顶：板（z 2.45）+ 前缘竖面（到主天花）。参考图门上方那条白带即前缘。
    sy0, sy1 = seams.SOFFIT_Y
    _mesh_box("Shell_Soffit", [
        ((X0, sy0, seams.SOFFIT_Z), (X1, sy1, seams.SOFFIT_Z + T)),
        ((X0, sy1, seams.SOFFIT_Z), (X1, sy1 + 0.02, Z1)),
    ], mat_ceil, col, zone)

    # 北墙（+Y，书桌/书架那面）
    north_wall = _mesh_box("Shell_Wall_North", [((X0, Y1, Z0), (X1, Y1 + T, Z1))], mat_wall, col, zone)
    # 南墙（-Y，只有 x≥0.40；x<0.40 是楼梯间）。墙在房间外侧（Y0-T..Y0）
    _mesh_box("Shell_Wall_South", [((RX1, Y0 - T, Z0), (X1, Y0, Z1))], mat_wall_south, col, zone)
    # 西墙（-X，带通走廊门洞）
    west_wall = _mesh_box("Shell_Wall_West", _west_wall_boxes(), mat_wall_west, col, zone)
    # 东墙（+X）：南端到墙角的储物间门洞 + 北段通门厅的门洞。
    storage_y0, storage_y1 = seams.EAST_STORAGE_DOOR_Y
    storage_top = seams.EAST_STORAGE_DOOR_TOP_Z
    ey0, ey1 = seams.EAST_DOOR_Y
    ez1 = seams.EAST_DOOR_Z[1]
    east_wall = _mesh_box("Shell_Wall_East", [
        ((X1, storage_y0, storage_top), (X1 + T, storage_y1, Z1)), # 储物间门洞上方过梁
        ((X1, ey0, ez1), (X1 + T, ey1, Z1)),               # 门厅门洞上方过梁
        ((X1, ey1, Z0), (X1 + T, Y1, Z1)),                 # 门厅洞口以北
    ], mat_wall, col, zone)

    # Inset the middle bay without moving the two measured door openings.
    section = seams.EAST_ART_WALL_PROFILE
    outline = [(x, y) for y, x in section] + [(X1 + T, ey0), (X1 + T, storage_y1)]
    _append_prism(east_wall.data, outline, Z0, Z1)

    decal_spec = Path(__file__).resolve().parents[1] / "work/wall_decals.json"
    decals = json.loads(decal_spec.read_text(encoding="utf8"))["walls"]
    _wall_decals(north_wall, "north", decals["north"])
    _wall_decals(east_wall, "east", decals["east"])
    _wall_decals(west_wall, "west", decals["west"])

    mat_trim = materials.get("paint.joinery_eggshell")
    t, z = SKIRT_T, SKIRT_TOP
    south_door_x0 = min(x for x, _ in DOOR_PROFILE)
    south_door_x1 = max(x for x, _ in DOOR_PROFILE)
    east_casing_south, east_casing_north = seams.EAST_DOOR_CASING_Y
    storage_casing_end = seams.EAST_STORAGE_CASING_Y
    skirting = _mesh_box("Shell_Skirting", [
        ((X0, Y1 - t, Z0), (X1, Y1, z)),
        ((X0, WY1, Z0), (X0 + t, Y1 - t, z)),
        ((X1 - t, east_casing_north, Z0), (X1, Y1 - t, z)),
        ((RX1, Y0, Z0), (south_door_x0, Y0 + t, z)),
        ((south_door_x1, Y0, Z0), (X1, Y0 + t, z)),
    ], mat_trim, col, zone)
    middle_trim = [(X1, storage_casing_end)]
    middle_trim.extend((x, y) for y, x in section if storage_casing_end < y < east_casing_south)
    middle_trim.append((X1, east_casing_south))
    _append_prism(skirting.data, middle_trim + [(x - t, y) for x, y in reversed(middle_trim)], Z0, z)
    _cornice(col, zone, mat_trim)

    # 楼梯间：后墙 + 东侧壁（洞口的另外两面）
    # Continue the walls above the room ceiling without closing the stair opening.
    stair_wall_top = Z1 + .85  # Round 56: inferred enclosure height; upper landing is unmeasured.
    _mesh_box("Shell_StairBack", [((RX0, RY0, Z0), (RX1, RY0 + T, stair_wall_top))], mat_wall_south, col, zone)
    _mesh_box("Shell_StairSide", [((RX1, RY0, Z0), (RX1 + T, Y0, stair_wall_top))], mat_wall_south, col, zone)

    # 三个机位量得楼梯脚外侧的墙脚和走廊内短凸柱。深处顶板与收尾墙沿现有开口近似延伸。
    passage = json.loads((Path(__file__).resolve().parents[1] / "work/west_passage.json")
                         .read_text(encoding="utf8"))["room_local_m"]
    py, px = passage["south_wall_y"], passage["approximate_rear_x"]
    top = passage["approximate_head_z"]
    _mesh_box("Shell_Corridor", [
        ((px, py - T, Z0), (RX0, py, top)),
        ((px - T, py, Z0), (px, WY1, top)),
        ((px, WY1, Z0), (X0, WY1 + T, top)),
        ((px, py, top), (X0, WY1, top + T)),
        ((X0, py - T, top), (RX0, seams.SOFFIT_Y[0], top + T)),
        ((RX0, RY0, top), (RX0 + .31, Y0, top + T)),
    ], mat_wall_south, col, zone)
    rx = passage["visible_return_x"]
    _mesh_box("Shell_CorridorReturn", [
        ((rx - .085, py, Z0), (rx, passage["return_north_y"], passage["return_height"])),
    ], mat_trim, col, zone)
    corridor_floor = _mesh_box("Shell_CorridorFloor", [
        ((px, py, Z0 - T), (X0, WY1, Z0)),
        ((X0, py, Z0 - T), (RX0, Y0, Z0)),
    ], mat_floor, col, zone)
    face_uv(corridor_floor, grain=1)

    return zone
