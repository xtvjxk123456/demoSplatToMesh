"""east_wall：北段门厅门（带玻璃亮窗和帘子）、南端储物间门及门上挂画。

2026-12-03 深度实测（ref_north_door）：门洞 y 0.55..1.37、洞顶 z≈2.27，
上部 z 2.05..2.27 是玻璃亮窗，帘子挂在门内侧。

墙内表面 x = seams.EAST_WALL_X（1.71），门扇内退，门套向室内（-x）凸出。
门洞由 shell 开出；东墙的贴纸属贴图层，不建几何。
"""
import scene_helpers
from _geom import boxes

import materials
import seams

X = seams.EAST_WALL_X
T = 0.045          # 门板厚度
Y0, Y1 = seams.EAST_DOOR_Y
Z0, Z1 = seams.EAST_DOOR_Z
G0, G1 = seams.EAST_DOOR_GLASS_Z


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("east_wall")
    zone = scene_helpers.make_zone_root("east_wall", col, cfg, "east_wall", parent=root)

    mat_door = materials.get("paint.joinery_satin")
    mat_glass = materials.get("plastic.white_gloss")
    mat_curtain = materials.get("fabric.curtain_beige")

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

    # 3) 帘子：门内侧一片薄板，**只到亮窗下沿**（参考图玻璃是露出来的）
    boxes("East_DoorCurtain", [
        ((X - 0.10, Y0 - 0.06, 0.10), (X - 0.07, Y1 + 0.06, G0 - 0.02)),
    ], mat_curtain, col, zone)

    # 4) 门套（贴脸）：围绕洞口一圈，凸出墙面 2cm，让门在平光下也能读出来
    AW = 0.06
    boxes("East_DoorArchitrave", [
        ((X - 0.02, Y0 - AW, 0.0), (X, Y0, Z1 + AW)),
        ((X - 0.02, Y1, 0.0), (X, Y1 + AW, Z1 + AW)),
        ((X - 0.02, Y0 - AW, Z1), (X, Y1 + AW, Z1 + AW)),
    ], mat_door, col, zone)

    # 5) 储物间平板门。2026-12-04 ref_east_window：射线与 x=X 平面求交，深度交叉验证。
    sy0, sy1 = seams.EAST_STORAGE_DOOR_Y
    leaf_top = 2.03  # 实测门扇上沿，底部取地板 z=0
    leaf_x = X + seams.WALL_T - T  # 延续门厅门内退做法，45mm 门扇完整落在 60mm 墙厚内
    gap = 0.002  # 装配留缝，两侧各 2mm
    boxes("East_StorageDoor", [
        ((leaf_x, sy0 + gap, Z0), (X + seams.WALL_T, sy1 - gap, leaf_top)),
    ], mat_door, col, zone)

    # 门套宽 50mm、凸出 20mm（按任务给定）；北柱盖住侧缝，南侧到墙角省略立柱。
    storage_aw = 0.05
    trim_north = sy1 - 0.005  # 向洞口压入 5mm，盖过 2mm 侧缝
    boxes("East_StorageDoorArchitrave", [
        ((X - 0.02, trim_north, Z0), (X, trim_north + storage_aw, leaf_top)),
        ((X - 0.02, sy0, leaf_top), (X, trim_north + storage_aw, seams.EAST_STORAGE_DOOR_TOP_Z)),
    ], mat_door, col, zone)

    # 同机位实测把手中心 y≈-1.06、z≈1.05，从门扇向室内伸 40mm。
    handle_y, handle_z = -1.06, 1.05
    boxes("East_StorageDoorHandle", [
        ((leaf_x - 0.03, handle_y - 0.006, handle_z - 0.006),
         (leaf_x, handle_y + 0.006, handle_z + 0.006)),
        ((leaf_x - 0.04, handle_y - 0.008, handle_z - 0.02),
         (leaf_x - 0.03, handle_y + 0.008, handle_z + 0.02)),
    ], materials.get("metal.hardware_satin"), col, zone)

    # 同机位实测挂画外沿；按给定总厚 20mm 贴墙，浅色背板留 5mm 可见细边。
    py0, py1 = -1.52, -0.98
    pz0, pz1 = 2.10, 2.23
    frame_edge = 0.005
    boxes("East_StoragePictureFrame", [
        ((X - 0.015, py0, pz0), (X, py1, pz1)),
    ], mat_door, col, zone)
    boxes("East_StoragePictureFace", [
        ((X - 0.02, py0 + frame_edge, pz0 + frame_edge), (X - 0.015, py1 - frame_edge, pz1 - frame_edge)),
    ], materials.get("plastic.black_matte"), col, zone)

    return zone
