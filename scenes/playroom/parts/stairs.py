"""stairs：踏步 + 白色封闭斜梁侧板 + 车木栏杆/扶手/端柱。

与 shell 的接缝见 seams.s.floor_plane / s.stair_opening。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("stairs")
    zone = scene_helpers.make_zone_root("stairs", col, cfg, "stairs", parent=root)
    # TODO(P2-E): north.staircase —— 约 11~12 级，踏步 + closed stringer
    # TODO(P2-E): north.balustrade —— 纺锤栏杆阵列 + 方形斜扶手 + 车木端柱
    return zone
