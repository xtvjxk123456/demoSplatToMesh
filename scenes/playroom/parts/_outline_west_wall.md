# 西墙建模循环

衣柜归 `west_wall`，由柜体、门板和五组把手构成。柜角、门缝和把手端点的复核见 `work/wardrobe_landmarks.json`。

婴儿车包含前后轮、底架、座椅、内衬、遮阳篷和推把。本轮按 `stroller_a`、`stroller_b` 两个 splat 机位的同名地标重建近侧推把杆。远侧取近似轮距，杆径和握把形状按可见轮廓近似。座椅和遮阳篷的当前体块遮挡了推把杆中段，局部对位由两端地标复核。

两张原尺寸参考图用于三角化。接头的射线最近距离为 5.94 mm 和 1.06 mm，单区 Blender 装配网格中两端环的中心到拟合点均小于 0.63 mm，原图回投误差最大 2.65 px。坐标和证据见 `work/stroller_handle_landmarks.json`。

参考图中的车下阴影及轮廓周围的 splat 漂浮噪点作为 artefact 留在参考图。
