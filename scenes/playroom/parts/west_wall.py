"""west_wall：封闭双门衣柜 + 悬挂婴儿车。

贴墙面见 seams.s.west_wall。婴儿车是真实挂件，不是 floater。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("west_wall")
    zone = scene_helpers.make_zone_root("west_wall", col, cfg, "west_wall", parent=root)
    # TODO(P2-E): west.wardrobe_closed —— 双门高柜 + 竖向长把手，底面落地
    # TODO(P2-E): west.stroller —— 靠墙钩悬挂，离地 0.35~1.01 m
    return zone
