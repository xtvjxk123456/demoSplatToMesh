"""east_wall：窗（含米色卷帘）与窗下的低矮体（低置信）。

贴墙面见 seams.s.east_wall。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("east_wall")
    zone = scene_helpers.make_zone_root("east_wall", col, cfg, "east_wall", parent=root)
    # TODO(P2-E): east.window —— 窗框 + 米色卷帘半掩
    # TODO(P2-E): east.sill_low_band —— 窗台/暖气罩，未确认前不建
    return zone
