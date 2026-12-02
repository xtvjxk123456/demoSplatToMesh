"""part 共用的盒体构造工具（下划线开头 → 装配器会跳过，不会被当成 part）。"""
import bmesh
import bpy


def mesh_from(name, verts, faces, mat, col, parent):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(mat)
    col.objects.link(ob)
    ob.parent = parent
    return ob


def boxes(name, box_list, mat, col, parent):
    """把若干 (mn, mx) 盒体合成一个网格对象。"""
    verts, faces = [], []
    for mn, mx in box_list:
        b = len(verts)
        verts += [(mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]), (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                  (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]), (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2])]
        faces += [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)] + \
                 [(b + 0, b + 3, b + 2, b + 1), (b + 4, b + 5, b + 6, b + 7)]
    return mesh_from(name, verts, faces, mat, col, parent)
