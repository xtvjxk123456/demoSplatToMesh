"""south_wall：壁挂书桌（含显示器支臂）、儿童漂浮层板、开放书架、墙面贴纸。

贴墙面见 seams.s.south_wall；书架与衣柜在西南角相接（见 west_wall）。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)
    # TODO(P2-E): south.desk_wall_mounted —— 台面 + 显示器支臂 + 键盘 + 走线
    # TODO(P2-E): south.shelves_kids —— 5 层窄层板 + 封面朝外的绘本
    # TODO(P2-E): south.bookcase_open —— 开放书架（文件夹/平装书/桌游盒）
    # TODO(P2-E): south.wall_decals —— 平面贴花，用贴图不用几何
    return zone
