"""east_wall：东墙北段的门厅门（带玻璃亮窗 + 帘子）。

2026-12-03 深度实测（ref_north_door）：门洞 y 0.55..1.37、洞顶 z≈2.27，
上部 z 2.05..2.27 是玻璃亮窗，帘子挂在门内侧。

贴墙面 x = seams.EAST_WALL_X（1.71），厚度向室内（-x）展开。
洞是 shell 开的，本 part 只建门与窗帘；东墙的贴纸属贴图层，不建几何。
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

    return zone
