"""Four articulated toy shapes next to the south door."""
import json
from math import cos, sin, tau
from pathlib import Path

from mathutils import Matrix, Vector

import scene_helpers
from _detail import add_rings, rounded_boxes, tubes
from _geom import mesh_from


SPEC = Path(__file__).resolve().parents[1] / 'work/south_toys.json'


def _wheels(name, stations, col, zone, rubber, hubs):
    verts, faces, side = [], [], []
    for center, radius, span, thickness in stations:
        x, z = center
        for sign in (-1, 1):
            y = sign * span
            for rings, material_index in (([(y-sign*thickness, .89), (y-sign*thickness*.80, 1),
                (y-sign*thickness*.12, 1), (y, .92)], 0),
                ([(y+sign*.0001, .47), (y+sign*.0007, .40)], 1)):
                start = len(faces)
                add_rings(verts, faces, [[(x+radius*r*cos(tau*i/32), pos, z+radius*r*sin(tau*i/32))
                                        for i in range(32)] for pos, r in rings])
                side.extend([material_index]*(len(faces)-start))
    obj = mesh_from(name, verts, faces, rubber, col, zone)
    obj.data.materials.append(hubs)
    for index, face in enumerate(obj.data.polygons):
        face.material_index = side[index]
        face.use_smooth = len(face.vertices) == 4
    return obj


def build_south_toys(col, zone):
    specs = json.loads(SPEC.read_text(encoding='utf8'))['objects']
    palette = {key: scene_helpers.make_pbr_material('south_toy.'+key, rgb, .44)
               for key, rgb in {'rubber': (.018,.015,.013), 'red': (.50,.045,.029),
                   'yellow': (.72,.40,.075), 'cream': (.83,.70,.46),
                   'gray': (.21,.23,.22), 'hub': (.52,.48,.41)}.items()}
    for kind, spec in specs.items():
        length, width, height = spec['length_width_height_m']
        label = f'Floor_SouthToy_{kind.title()}'
        parts = []

        def block(suffix, bounds, color, radius=.003):
            scaled = [(tuple(v*d for v,d in zip(a,(length,width,height))),
                       tuple(v*d for v,d in zip(b,(length,width,height)))) for a,b in bounds]
            obj = rounded_boxes(label+suffix, scaled, palette[color], col, zone, radius)
            parts.append(obj)

        if kind == 'tractor':
            block('Chassis', [((-.40,-.25,.23),(.45,.25,.47))], 'rubber')
            block('Fenders', [((-.45,s,.48),(-.11,s+.14,.64)) for s in (-.45,.31)], 'red')
            block('Hood', [((-.05,-.235,.41),(.46,.235,.66))], 'red', .006)
            block('Cab', [((-.34,-.19,.49),(-.11,.19,.89))], 'rubber')
            block('Roof', [((-.40,-.245,.865),(-.045,.245,1))], 'red', .007)
            station = [(-.26,.284,.284),(.31,.194,.194)]
        elif kind == 'trailer':
            block('Undercarriage', [((-.41,-.355,.19),(.39,.355,.40))], 'red')
            block('Bed', [((-.453,-.47,.386),(.38,.47,.49)),
                          ((-.453,-.47,.49),(.38,-.37,1)), ((-.453,.37,.49),(.38,.47,1)),
                          ((-.453,-.37,.49),(-.36,.37,1)), ((.285,-.37,.49),(.38,.37,.96))], 'cream', .002)
            hitch = [(Vector((.34*length,0,.28*height)), Vector((.51*length,0,.28*height)))]
            parts.append(tubes(label+'Towbar',[(p,.0026) for p in hitch],palette['gray'],col,zone,sides=10))
            station = [(-.13,.189,.189),(.18,.174,.174)]
        elif kind == 'truck':
            block('Chassis', [((-.414,-.30,.24),(.38,.30,.46))], 'red')
            block('Hood', [((-.08,-.30,.44),(.365,.30,.59))], 'yellow')
            # An open cream cab with corner posts is visible from the west and overhead.
            block('Cab', [((-.40,-.38,.43),(-.084,.38,.57)),
                      ((-.40,-.38,.57),(-.32,-.28,.991)), ((-.40,.28,.57),(-.32,.38,.991)),
                      ((-.163,-.38,.57),(-.083,-.28,.991)), ((-.163,.28,.57),(-.083,.38,.991)),
                      ((-.40,-.38,.879),(-.08,-.29,1)), ((-.40,.29,.879),(-.08,.38,1)),
                      ((-.40,-.28,.879),(-.328,.28,1)), ((-.163,-.28,.879),(-.083,.28,1))], 'cream', .002)
            block('Blade', [((.348,-.45,.263),(.503,.45,.38)), ((.449,-.45,.153),(.50,.45,.263))], 'gray', .003)
            station = [(-.29,.262,.262),(.248,.213,.213)]
        else:
            block('Body', [((-.41,-.31,.38),(.327,.31,.69))], 'yellow', .008)
            block('Underside', [((-.40,-.22,.22),(.34,.22,.42))], 'rubber')
            block('Sills', [((-.40,s,.23),(.34,s+.08,.45)) for s in (-.31,.23)], 'yellow')
            block('Cab', [((-.33,-.24,.63),(-.041,.24,1))], 'yellow', .006)
            block('Bucket', [((.29,-.45,.20),(.49,.45,.34)), ((.43,-.45,.33),(.49,.45,.53))], 'gray')
            station = [(-.235,.182,.182),(.21,.165,.165)]
        wheel_data = [((pos*length, z*height), radius*height, .491*width, .199*width)
                      for pos, z, radius in station]
        parts.append(_wheels(label+'Wheels', wheel_data, col, zone, palette['rubber'],
                             palette['red'] if kind=='loader' else palette['hub']))
        fit = spec['mesh_refit']
        yaw, pitch, roll = fit['yaw_pitch_roll_rad']
        pose = (Matrix.Translation(fit['origin_local_m'])
                @ Matrix.Rotation(yaw, 4, 'Z')
                @ Matrix.Rotation(pitch, 4, 'Y')
                @ Matrix.Rotation(roll, 4, 'X')
                @ Matrix.Diagonal((*fit['scale_xyz'], 1.0)))
        for obj in parts:
            obj.matrix_basis = pose
