"""Visible desk leads traced from the Playroom splat views."""
import json
from math import cos, sin, tau
from pathlib import Path

from mathutils import Vector

import scene_helpers
from _detail import tubes


SPEC = Path(__file__).resolve().parents[1] / 'work/desk_cables.json'


def _smooth(points):
    points = list(map(Vector, points))
    curve = []
    for index, (b, c) in enumerate(zip(points, points[1:])):
        a = points[max(0, index - 1)]
        d = points[min(len(points) - 1, index + 2)]
        for j in range(6):
            t = j / 6
            curve.append(.5 * (2*b + (c-a)*t + (2*a-5*b+4*c-d)*t*t
                              + (-a+3*b-3*c+d)*t*t*t))
    return curve + [points[-1]]


def build_desk_cables(col, zone):
    data = json.loads(SPEC.read_text(encoding='utf8'))
    insulation = scene_helpers.make_pbr_material('desk.cable.black', (.019, .014, .012),
                                                  roughness=.58, specular=.24)
    tubes('North_DeskCableBundle', [(_smooth(points), .0027)
          for points in data['loose_cables_local_m']], insulation, col, zone, sides=9)

    coil = data['coil']
    a, b = map(Vector, (coil['axis_start_local_m'], coil['axis_end_local_m']))
    turns, radius = coil['turns'], coil['radius_m']
    rings = []
    for i in range(turns * 16 + 1):
        t = i / (turns * 16)
        phi = tau * turns * t
        rings.append(a.lerp(b, t) + Vector((radius*cos(phi), radius*sin(phi), 0)))
    head = _smooth([(.580, 1.499, 1.064), (.580, 1.488, .992), (.583, 1.495, .950), rings[0]])
    tail = _smooth([rings[-1], (.612, 1.523, .449), (.606, 1.552, .458), (.586, 1.571, .466)])
    tubes('North_DeskCoiledLead', [(head[:-1] + rings + tail[1:], coil['wire_radius_m'])],
          insulation, col, zone, sides=9)
