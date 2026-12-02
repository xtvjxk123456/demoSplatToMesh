# parts/

一个 zone 一个 `.py`，每个模块暴露 `build(root, cfg)`。

```python
import scene_helpers  # assemble_scene.py 已把 template/ 放进 sys.path

def build(root, cfg):
    col = scene_helpers.get_or_create_collection("south_wall")
    zone = scene_helpers.make_zone_root("south_wall", col, cfg, "south_wall", parent=root)
    # 往 zone 下挂几何……
```

## 本场景的 part 划分（工作契约见 `work/partition.json`）

| part | 负责的 inventory 物件 |
|---|---|
| `shell` | `shell.floor`、`shell.ceiling_upper_floor` |
| `stairs` | `north.staircase`、`north.balustrade` |
| `north_wall` | `north.door_main`、`north.wainscot_panels`、`north.wall_panels_black`(low) |
| `south_wall` | `south.desk_wall_mounted`、`south.shelves_kids`、`south.bookcase_open`、`south.wall_decals` |
| `west_wall` | `west.wardrobe_closed`、`west.stroller` |
| `east_wall` | `east.window`、`east.sill_low_band`(low) |

## 约定

- 一个 part = 一个文件 = 一个 collection = 一个 owner；对象名登记在 `work/ownership.json`。
- 跨区接缝写进 `seams.py`，两侧 `import seams` 取同一个常量，不靠口头约定。
- 材质统一走 `materials.py` 的 `get(name)`，不要在 part 里就地建材质。
- `seams.py` / `materials.py` 是契约模块（装配器会跳过），下划线开头的文件也会被跳过。
- 天花要在楼梯口处开口（`seams.s.stair_opening`），否则会挡住楼梯上端。
