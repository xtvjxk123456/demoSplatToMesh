# parts/

一个 zone 一个 `.py`，每个模块暴露 `build(root, cfg)`。

```python
import scene_helpers  # assemble_scene.py 已把 template/ 放进 sys.path

def build(root, cfg):
    col = scene_helpers.get_or_create_collection("desk_area")
    zone = scene_helpers.make_zone_root("desk_area", col, cfg, "main_desk", parent=root)
    # 往 zone 下挂几何……
```

约定（见 AGENTS.md §4.3）：
- 一个 part = 一个文件 = 一个 collection = 一个 owner；
- 跨区接缝坐标写进 `seams.py`，双方 import，不靠口头约定；
- 材质统一走 `materials.py`，避免同名不同参；
- 文件名以下划线开头的模块会被装配器跳过。
