"""用原图上的同名地标三角化，并报告参考点和成品点的回投误差。"""

import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from footprint_z0 import cam_arrays, project


def triangulate(cameras, observations):
    origins, directions = [], []
    for view, (u, v) in observations.items():
        rotation, origin, fx, fy, cx, cy = cam_arrays(cameras[view])
        ray = rotation @ [(u - cx) / fx, -(v - cy) / fy, -1.0]
        origins.append(origin)
        directions.append(ray / np.linalg.norm(ray))

    origins = np.asarray(origins)
    directions = np.asarray(directions)
    projectors = np.eye(3) - directions[:, :, None] * directions[:, None, :]
    matrix = projectors.reshape(-1, 3)
    point, _, rank, _ = np.linalg.lstsq(
        matrix, (projectors @ origins[:, :, None]).ravel(), rcond=None
    )
    if rank != 3 or np.any(np.sum((point - origins) * directions, axis=1) <= 0):
        raise ValueError("地标需要有视差，并位于所有观测相机前方")
    distances = np.linalg.norm(np.cross(point - origins, directions), axis=1)
    angles = [
        np.degrees(np.arccos(np.clip(abs(a @ b), 0, 1)))
        for a, b in combinations(directions, 2)
    ]
    return point, distances, max(angles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poses", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    poses = json.loads(args.poses.read_text(encoding="utf-8"))
    cameras = {camera["id"]: camera for camera in poses["cameras"]}
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    report = {"coordinate_frame": "calibrated world XYZ (m)", "landmarks": {}}
    for name, landmark in spec["landmarks"].items():
        observations = landmark["reference_uv"]
        if len(observations) < 2:
            parser.error(f"{name} 需要至少两个机位的原图地标")
        try:
            point, distances, angle = triangulate(cameras, observations)
        except (KeyError, ValueError) as error:
            parser.error(f"{name}: {error}")
        row = {"world_m": point.tolist(), "max_ray_angle_deg": angle, "views": {}}
        for (view, uv), distance in zip(observations.items(), distances):
            fitted_uv, _ = project(cameras[view], point)
            view_row = {
                "reference_uv": uv,
                "reference_ray_distance_m": float(distance),
                "triangulation_error_px": float(np.linalg.norm(fitted_uv[0] - uv)),
            }
            if "new_world_m" in landmark:
                model_uv, visible = project(cameras[view], landmark["new_world_m"])
                view_row["model_error_px"] = (
                    float(np.linalg.norm(model_uv[0] - uv)) if visible[0] else None
                )
            row["views"][view] = view_row
        report["landmarks"][name] = row

    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
