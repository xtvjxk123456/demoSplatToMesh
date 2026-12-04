"""East hall door, storage door and picture. Measurements: work/spec_batch2.json."""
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

    # ref_north_door / ref_overview_nw curtain edges, projected to local x=1.71.
    curtain_y0, curtain_y1, curtain_top = 0.63, 1.49, 2.04
    boxes("East_DoorCurtain", [
        ((X - 0.10, curtain_y0, 0.10), (X - 0.07, curtain_y1, curtain_top)),
    ], mat_curtain, col, zone)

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

    # ref_east_window / ref_overview_nw wall-constrained compromise.
    # The ref_south_shelves ray intersections disagree in depth (spec_batch2.json).
    py0, py1 = -1.48, -1.02
    pz0, pz1 = 2.11, 2.38
    frame_edge = 0.005
    boxes("East_StoragePictureFrame", [
        ((X - 0.015, py0, pz0), (X, py1, pz1)),
    ], mat_door, col, zone)
    boxes("East_StoragePictureFace", [
        ((X - 0.02, py0 + frame_edge, pz0 + frame_edge), (X - 0.015, py1 - frame_edge, pz1 - frame_edge)),
    ], materials.get("plastic.black_matte"), col, zone)

    return zone
