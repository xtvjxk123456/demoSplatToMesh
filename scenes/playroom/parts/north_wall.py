"""north_wall：主门、护墙板、两块黑色面板（低置信，待确认）。

贴墙面见 seams.s.north_wall。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("north_wall")
    zone = scene_helpers.make_zone_root("north_wall", col, cfg, "north_wall", parent=root)
    # TODO(P2-E): north.door_main —— 六格压花平板门 + 执手 + 门框
    # TODO(P2-E): north.wainscot_panels —— 门左与楼梯下的门板式护墙板
    # TODO(P2-E): north.wall_panels_black —— 先确认是暖气罩/格栅还是别的，未确认前不建
    return zone
