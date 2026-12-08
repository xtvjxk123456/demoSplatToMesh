"""Reclined stroller seat, contracted hood and suspended basket from measured profiles."""
from math import cos, pi, sin, tau

from mathutils import Vector

from _detail import add_rings, face_uv, subdiv, tubes
from _geom import mesh_from


def _fabric(name, rows, material, col, zone, thickness):
    count = len(rows[0])
    vertices = [point for row in rows for point in row]
    faces = [(i * count + j, i * count + j + 1, (i + 1) * count + j + 1,
              (i + 1) * count + j) for i in range(len(rows) - 1) for j in range(count - 1)]
    obj = subdiv(face_uv(mesh_from(name, vertices, faces, material, col, zone)))
    modifier = obj.modifiers.new('Sewn fabric thickness', 'SOLIDIFY')
    modifier.thickness = thickness
    modifier.offset = 0
    return obj


def _seat(sections, insets, navy, blue, col, zone):
    # The flanks are raised and the middle sags, with shallow folds around the lower seat.
    liner = []
    for i, (y, z, near, far, hollow) in enumerate(sections):
        near_inset = insets["near"][i] if i < len(insets["near"]) else 0
        far_inset = insets["far"][i] if i < len(insets["far"]) else 0
        row = []
        for j in range(21):
            t = j / 20
            belly = sin(pi*t)
            rim = .021 * sin(pi*t*2)**2 * (1 - belly)
            wrinkle = .009 * sin(tau*(3.6*t + .21*i)) * belly**1.5
            x = far + (near-far)*t + far_inset*(1-t)**4 - near_inset*t**4
            row.append((x, y - .011*belly,
                        z - hollow*belly**1.6 + rim + wrinkle))
        liner.append(row)
    _fabric('West_StrollerLiner', liner, blue, col, zone, .015)
    exterior = [[(x, y - .029, z - .047 - .024*sin(pi*j/20))
                 for j, (x,y,z) in enumerate(points)] for points in liner]
    _fabric('West_StrollerBody', exterior, navy, col, zone, .009)
    welt = [(list(zip(*liner))[i], .009) for i in (0, -1)]
    welt.append((liner[-1], .008))
    tubes('West_StrollerPiping', welt, blue, col, zone, sides=12)

    def strap(indices):
        return [Vector(liner[row][column]) + Vector((0, -.003, .008))
                for row, column in indices]

    straps = [(strap([(1, 6),(2, 6),(3, 6),(4, 7),(5, 8)]), .0075),
              (strap([(1, 14),(2, 14),(3, 14),(4, 13),(5, 11)]), .0075),
              (strap([(7, 10),(6, 10)]), .009)]
    tubes('West_StrollerHarness', straps, navy, col, zone, sides=10)


def _hood(tip, fit, cream, col, zone):
    # Keep the measured attachment as the near-side datum. The hidden side is fit to the three masks.
    near = Vector(tip) + Vector(fit["near_hem_offset_m"])
    far = Vector(tip) + Vector((-.389, -.027, .004)) + Vector(fit["far_hem_offset_m"])
    dy, dz = fit["crown_yz_offset_m"]
    courses = ((-.482,.904,0),(-.491,.925,.011),(-.515,.969,.014),
               (-.543,1.005,.008),(-.570,1.013,.012),(-.593,.997,.010),
               (-.615,.975,.008),(-.628,.946,.0))
    rows = []
    for i, (crown_y, crown_z, fullness) in enumerate(courses):
        t = i / (len(courses)-1)
        exponent = .68 + fit["rear_arch_offset"] + (1-t)*fit["front_arch_offset"]
        row = []
        for j in range(25):
            u = j / 24
            arch = sin(pi*u)**exponent
            p = far.lerp(near, u)
            p.x += (u-.5)*(.046*sin(pi*t) + .023*arch) + fit["crown_x_offset_m"]*arch
            edge_y = p.y - (.100 + fit["rear_travel_offset_m"])*t
            crown_depth = crown_y + dy + (u-.5)*(fit["cross_canopy_y_skew_m"] - .014)
            p.y = edge_y*(1-arch) + crown_depth*arch
            crown_height = crown_z + dz + (t-.5)*fit["crown_pitch_offset_m"]
            p.z = (p.z + .039*t)*(1-arch) + crown_height*arch
            p.z += fullness * sin(6*pi*u + 2*pi*t) * arch
            row.append(p)
        rows.append(row)
    _fabric('West_StrollerCanopy', rows, cream, col, zone, .0048)
    hems = [(rows[i], .0040 if i == 0 else .0029) for i in (0, 3, 7)]
    tubes('West_StrollerCanopyWelt', hems, cream, col, zone, sides=10)


def _basket(navy, col, zone):
    verts, faces = [], []
    sections = ((.100, -.379, .142, .083), (.139, -.394, .165, .143),
                (.233, -.400, .182, .195), (.341, -.412, .196, .206))
    rings = [[(-1.824 + rx*cos(tau*j/40), cy + ry*sin(tau*j/40), z - .015*cos(tau*j/40))
              for j in range(40)] for z, cy, rx, ry in sections]
    for z, cy, rx, ry in ((.337,-.412,.184,.196),(.225,-.400,.166,.182),(.145,-.394,.151,.132)):
        rings.append([(-1.824+rx*cos(tau*j/40), cy+ry*sin(tau*j/40), z - .015*cos(tau*j/40)) for j in range(40)])
    add_rings(verts, faces, rings)
    subdiv(face_uv(mesh_from('West_StrollerBasket', verts, faces, navy, col, zone)))
    tubes('West_StrollerBasketWelt', [(rings[3] + [rings[3][0]], .0042)], navy, col, zone, sides=9)


def build_stroller_seat(layout, navy, blue, cream, col, zone):
    _seat(layout['liner_sections'], layout['canopy_fit']['liner_insets_m'], navy, blue, col, zone)
    _hood(layout['landmarks']['hood_near_tip']['point_room_local_m'], layout['canopy_fit'], cream, col, zone)
    _basket(navy, col, zone)
