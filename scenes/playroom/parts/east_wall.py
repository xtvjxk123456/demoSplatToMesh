"""east_wall：+X 墙。

2026-12-03 A1 实测改判：这面墙**没有窗**，是贴纸墙（火箭 + 黑框画）。
原来的窗 / 卷帘 / 窗台是误判，已从 inventory 移除（`east.window` → `east.wall_decals`）。

贴纸属于贴图层面，本 part 因此**不建几何**；保留这个 part 是为了让
「一个 zone = 一个 part = 一个 collection」的契约完整，也方便以后加贴花。
"""


def build(root, cfg):
    # 不建几何：墙面由 shell 的 Shell_Wall_East 提供。
    return None
