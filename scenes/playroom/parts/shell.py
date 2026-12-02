"""shell：地板、天花（上层木地板底面）、四面墙。

P2-D 只建根，不含几何（P2-E 再建）。归属见 work/partition.json。
天花必须在楼梯口处开口，否则会挡住楼梯上端（见 seams.s.stair_opening）。
"""
import scene_helpers


def build(root, cfg):
    col = scene_helpers.get_or_create_collection("shell")
    zone = scene_helpers.make_zone_root("shell", col, cfg, "shell", parent=root)
    # TODO(P2-E): shell.floor 地板（注意参考图过曝，材质按 ref 估不要照抄纯白）
    # TODO(P2-E): shell.ceiling_upper_floor 天花 = 上层木地板底面，需留楼梯口
    return zone
