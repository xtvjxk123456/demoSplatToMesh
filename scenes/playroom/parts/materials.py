"""材质登记表：同名同参，避免各 part 各建一份。

颜色是**按参考图的初估值**，不是量测值 —— P2-E 用 renders/ref/ 逐件校准后改这里，
不要在各 part 里就地改颜色（那样同名材质会分裂成多个）。

用法（只能在 Blender 内跑）:
    import materials
    mat = materials.get("wood.stair_tread")
"""

MATERIALS = {
    # 建筑面
    "paint.wall_matte": dict(color=(0.85, 0.77, 0.60), roughness=0.88, specular=0.30),
    # 天花是刷白的（参考图为白色带檐口）；"ceiling_wood" 只留给真正的木饰面天花
    "paint.ceiling_white": dict(color=(0.86, 0.85, 0.82), roughness=0.90, specular=0.25),
    "paint.ceiling_wood": dict(color=(0.52, 0.36, 0.18), roughness=0.62, specular=0.35),
    # 地板：暖色橡木
    "paint.floor_light": dict(color=(0.52, 0.31, 0.13), roughness=0.55, specular=0.42),
    # 白色定制件（门、衣柜、层板、护墙板）
    "paint.joinery_satin": dict(color=(0.89, 0.87, 0.82), roughness=0.50, specular=0.45, coat=0.05),
    "paint.joinery_eggshell": dict(color=(0.90, 0.89, 0.86), roughness=0.62, specular=0.35),
    # 木作
    "wood.stair_tread": dict(color=(0.46, 0.31, 0.16), roughness=0.48, specular=0.45),
    "wood.baluster": dict(color=(0.50, 0.34, 0.18), roughness=0.45, specular=0.50),
    "wood.handrail": dict(color=(0.42, 0.28, 0.14), roughness=0.40, specular=0.55),
    "wood.desk_top": dict(color=(0.40, 0.27, 0.14), roughness=0.42, specular=0.50),
    # 软装
    "fabric.curtain_beige": dict(color=(0.72, 0.63, 0.50), roughness=0.90, specular=0.20),
    "fabric.stroller_grey": dict(color=(0.42, 0.45, 0.47), roughness=0.85, specular=0.25),
    # 五金与塑料
    "metal.hardware_satin": dict(color=(0.72, 0.72, 0.73), roughness=0.32, metallic=1.0),
    "plastic.black_matte": dict(color=(0.05, 0.05, 0.05), roughness=0.70, specular=0.30),
    "plastic.white_gloss": dict(color=(0.90, 0.90, 0.90), roughness=0.25, specular=0.50, coat=0.2),
    # 玩具/软装色板（泡沫垫、豆袋、童桌椅、书脊）
    "toy.red": dict(color=(0.55, 0.06, 0.07), roughness=0.65, specular=0.25),
    "toy.yellow": dict(color=(0.85, 0.62, 0.05), roughness=0.65, specular=0.25),
    "toy.blue": dict(color=(0.06, 0.18, 0.55), roughness=0.65, specular=0.25),
    "toy.green": dict(color=(0.18, 0.45, 0.15), roughness=0.65, specular=0.25),
    "toy.orange": dict(color=(0.80, 0.35, 0.05), roughness=0.65, specular=0.25),
    "toy.purple": dict(color=(0.35, 0.12, 0.45), roughness=0.65, specular=0.25),
    "toy.pink": dict(color=(0.85, 0.45, 0.55), roughness=0.65, specular=0.25),
    "toy.grey": dict(color=(0.45, 0.45, 0.47), roughness=0.70, specular=0.20),
}


def get(name, imperfection=True):
    """按登记表建材质（同名复用）。imperfection 给 Principled 叠微粗糙度/颗粒。"""
    import scene_helpers

    if name not in MATERIALS:
        raise KeyError("unregistered material %r (known: %s)"
                       % (name, ", ".join(sorted(MATERIALS))))
    params = MATERIALS[name]
    mat = scene_helpers.make_pbr_material(name, **params)
    if imperfection:
        scene_helpers.add_micro_imperfection(mat)
    return mat


def names():
    return sorted(MATERIALS)
