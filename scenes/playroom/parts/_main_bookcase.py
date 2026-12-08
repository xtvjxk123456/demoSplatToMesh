"""Measured visible contents of the five open tiers in the Playroom bookcase."""
import json
from pathlib import Path

import bpy

import scene_helpers
from _geom import mesh_from


SCENE = Path(__file__).resolve().parents[1]


def build_main_books(col, zone, layout):
    paper = scene_helpers.make_pbr_material("paper.main_bookcase.pages", (.42, .34, .24), .83)
    board = scene_helpers.make_pbr_material("paper.main_bookcase.box_sides", (.28, .18, .10), .76)
    printed = scene_helpers.make_pbr_material("paper.main_bookcase.printed", (.46, .32, .22), .72)
    tree = printed.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(SCENE / "data/detail_decals/main_bookcase.png"), check_existing=True)
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
    tier_names = ("Top", "Games", "Middle", "Papers", "Binders")
    for tier, name in enumerate(tier_names):
        vertices, faces, spine_uv, side_materials = [], [], {}, {}
        for record in (r for r in layout["contents"] if r["tier"] == tier):
            first = len(vertices)
            corners = [tuple(p) for p in record["front_local_m"]]
            thickness = record["model_thickness_m"]
            vertices.extend(corners + [(x, y + thickness, z) for x, y, z in corners])
            faces.extend(tuple(first + i for i in face) for face in (
                (0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
                (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)))
            u0, v0, u1, v1 = record["atlas_uv_bounds"]
            spine_uv[first] = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            side_materials[first] = 2 if record["kind"] in ("box", "binder", "prop") else 0

        obj = mesh_from(f"North_BookcaseBooks{name}", vertices, faces, paper, col, zone)
        obj.data.materials.append(printed)
        obj.data.materials.append(board)
        layer = obj.data.uv_layers.new(name="SpineAtlas").data
        for polygon in obj.data.polygons:
            first = min(polygon.vertices) // 8 * 8
            if max(polygon.vertices) != first + 3:
                polygon.material_index = side_materials[first]
                continue
            polygon.material_index = 1
            for i in polygon.loop_indices:
                layer[i].uv = spine_uv[first][obj.data.loops[i].vertex_index - first]
