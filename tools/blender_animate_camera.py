"""动画相机路径生成与渲染：从 JSON 配置生成相机路径，渲染动画序列。

用途：
  blender -b scenes/playroom/scene.blend --python tools/blender_animate_camera.py -- \
      --path work/anim_path.json --out-dir renders/anim

配置文件格式（work/anim_path.json）：
{
  "camera_path": {
    "type": "circle",           // 路径类型：circle / linear / named
    "center": [0.0, 0.0, 1.6],  // 圆心（circle 路径）
    "radius": 3.0,              // 半径（circle 路径）
    "up": [0.0, 0.0, 1.0],      // 上方向
    "frames": 120,              // 总帧数
    "fps": 24,                  // 帧率
    "easing": "smoothstep"      // 缓动：linear / smoothstep / easein / easeout
  },
  "key_poses": [                // 关键帧（可选，用于多段动画）
    {"name": "intro", "camera": "ref_overview_se", "duration_frames": 30},
    ...
  ],
  "output": {
    "dir": "scenes/playroom/renders/anim",
    "format": "PNG",
    "resolution": [1080, 1080],
    "samples": 64
  }
}

输出：
  - renders/anim/0001.png ~ 0120.png（帧序列）
  - renders/anim/anim.mp4（可选，若 ffmpeg 存在）
"""
import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

# 引入模板目录
TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "template")
if TEMPLATE_DIR not in sys.path:
    sys.path.insert(0, TEMPLATE_DIR)
import edge_compare  # noqa: E402

SENSOR_WIDTH = 36.0


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="动画相机路径生成与渲染")
    p.add_argument("--path", required=True, help="相机路径配置 JSON")
    p.add_argument("--out-dir", default=None, help="输出目录（默认读配置）")
    p.add_argument("--start-frame", type=int, default=1, help="起始帧号")
    p.add_argument("--debug", action="store_true", help="调试模式：只渲染首尾帧")
    return p.parse_args(argv)


def create_pivot_object(name="ANIM_PIVOT"):
    """创建动画 pivot 空物体，用于相机绕其旋转。"""
    pivot = bpy.data.objects.new(name, None)
    pivot.empty_display_type = "ARROWS"
    pivot.location = (0.0, 0.0, 0.0)
    bpy.context.scene.collection.objects.link(pivot)
    return pivot


def create_path_curve(path_type="circle", center=(0.0, 0.0, 1.6), radius=3.0,
                      up=(0.0, 0.0, 1.0), frames=120):
    """创建相机路径曲线（NURBS 圆形或折线）。"""
    if path_type == "circle":
        # 创建圆形路径
        bpy.ops.curve.primitive_nurbs_circle_add(radius=radius, location=center)
        curve = bpy.context.active_object
        curve.name = "ANIM_PATH"

        # 调整法线方向
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.curve.select_all(action='SELECT')
        bpy.ops.curve.normals_make_consistent()
        bpy.ops.object.mode_set(mode='OBJECT')

        # 旋转到指定上方向
        up_vec = Vector(up)
        target_up = Vector((0.0, 0.0, 1.0))
        if abs(up_vec.dot(target_up)) < 0.99:
            rot = target_up.rotation_difference(up_vec)
            curve.rotation_euler = rot.to_euler()

        return curve

    elif path_type == "linear":
        # 创建折线路径（从 key_poses 推断）
        curve_data = bpy.data.curves.new("ANIM_PATH", type='CURVE')
        curve_data.dimensions = '3D'
        curve_data.resolution_u = 2

        # 创建样条
        spline = curve_data.splines.new(type='POLY')
        spline.points.add(len(center) - 1)

        for i, pt in enumerate(center):
            spline.points[i].co = (pt[0], pt[1], pt[2], 1.0)

        curve = bpy.data.objects.new("ANIM_PATH", curve_data)
        bpy.context.scene.collection.objects.link(curve)
        return curve

    return None


def setup_cameras_from_poses(scene, poses_path):
    """从 poses.json 加载相机定义到场景。"""
    with open(poses_path, 'r', encoding='utf-8') as f:
        poses = json.load(f)

    cameras = {}
    for spec in poses.get("cameras", []):
        cid = spec.get("id", "cam")
        w = int(spec.get("width", 900))
        h = int(spec.get("height", w))

        cd = bpy.data.cameras.new(cid)
        cd.sensor_fit = "HORIZONTAL"
        cd.sensor_width = SENSOR_WIDTH
        fx = float(spec["fx"])
        cd.lens = SENSOR_WIDTH * fx / w
        cd.shift_x = (float(spec.get("cx", w / 2.0)) - w / 2.0) / w
        cd.shift_y = -(float(spec.get("cy", h / 2.0)) - h / 2.0) / h

        cam_obj = bpy.data.objects.new(cid, cd)
        cam_obj.matrix_world = Matrix(spec["c2w"])
        scene.collection.objects.link(cam_obj)
        cameras[cid] = cam_obj

    return cameras


def animate_camera_path(curve, pivot, cameras, key_poses, frames, easing="smoothstep"):
    """根据配置给相机设置动画关键帧。"""
    scene = bpy.context.scene
    camera_obj = bpy.data.objects.new("ANIM_CAM", bpy.data.cameras.new("ANIM_CAM"))
    scene.collection.objects.link(camera_obj)

    # 约束：相机跟随路径
    follow_path = camera_obj.constraints.new(type='FOLLOW_PATH')
    follow_path.target = curve
    follow_path.use_curve_follow = True
    follow_path.use_fixed_location = True

    # 约束：_look_at pivot（用追踪约束）
    track = camera_obj.constraints.new(type='TRACK_TO')
    track.target = pivot
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'

    # 清除已有关键帧
    if camera_obj.animation_data:
        camera_obj.animation_data.action = None

    # 设置关键帧
    if key_poses:
        # 多段动画：按 key_poses 分段
        current_frame = scene.frame_start
        for key in key_poses:
            cam_name = key.get("camera")
            duration = key.get("duration_frames", frames // len(key_poses))

            if cam_name and cam_name in cameras:
                # 锁定相机到指定相机的朝向
                source_cam = cameras[cam_name]

                # 在起始帧设置位置
                scene.frame_set(current_frame)
                camera_obj.location = source_cam.location
                camera_obj.rotation_euler = source_cam.rotation_euler

                camera_obj.keyframe_insert(data_path="location", frame=current_frame)
                camera_obj.keyframe_insert(data_path="rotation_euler", frame=current_frame)

                # 计算下一个关键帧
                next_frame = current_frame + duration
                if next_frame <= scene.frame_end:
                    # 简单线性插值
                    camera_obj.keyframe_insert(data_path="location", frame=next_frame)
                    camera_obj.keyframe_insert(data_path="rotation_euler", frame=next_frame)

                current_frame = next_frame
    else:
        # 单段圆周动画：匀速绕 pivot 旋转
        scene.frame_start = 1
        scene.frame_end = frames

        for frame in range(1, frames + 1):
            scene.frame_set(frame)

            # 路径进度（0-1）
            progress = (frame - 1) / (frames - 1) if frames > 1 else 0

            # 缓动处理
            if easing == "smoothstep":
                progress = progress * progress * (3 - 2 * progress)
            elif easing == "easein":
                progress = progress * progress
            elif easing == "easeout":
                progress = 1 - (1 - progress) * (1 - progress)

            follow_path.offset = progress * 100  # FOLLOW_PATH 使用百分比

            camera_obj.keyframe_insert(data_path="constraints[\"Follow Path\"].offset", frame=frame)

    return camera_obj


def setup_render(scene, resolution, samples, output_dir):
    """配置渲染设置。"""
    scene.render.resolution_x = resolution[0]
    scene.render.resolution_y = resolution[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -1.5

    # Cycles 设置
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True

    # 世界光（保持与 scene.blend 一致）
    if not scene.world:
        world = bpy.data.worlds.new("World")
        scene.world = world
        world.use_nodes = True
        nt = world.node_tree
        nt.nodes.clear()
        out_node = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs[0].default_value = (0.0, 0.0, 0.0, 1.0)
        bg.inputs[1].default_value = 1.0
        nt.links.new(bg.outputs["Background"], out_node.inputs["Surface"])


def render_animation(scene, camera_obj, output_dir, start_frame=1, debug=False):
    """渲染动画序列。"""
    os.makedirs(output_dir, exist_ok=True)

    # 确保相机有动画数据
    if not camera_obj.animation_data:
        print("ERROR: Camera has no animation data")
        return

    # 获取帧范围
    frame_start = scene.frame_start
    frame_end = scene.frame_end

    if debug:
        # 只渲染首尾帧
        frames_to_render = [frame_start, frame_end]
        print(f"DEBUG mode: rendering only frames {frames_to_render}")
    else:
        frames_to_render = range(frame_start, frame_end + 1)

    print(f"Rendering {len(frames_to_render)} frames...")

    for frame in frames_to_render:
        scene.frame_set(frame)

        # 渲染
        filepath = os.path.join(output_dir, f"{frame:04d}.png")
        scene.render.filepath = filepath

        bpy.ops.render.render(write_still=True)
        print(f"Rendered: {filepath}")

    print(f"Animation rendered to: {output_dir}")


def main():
    args = parse_args()

    # 加载配置
    with open(args.path, 'r', encoding='utf-8') as f:
        config = json.load(f)

    scene = bpy.context.scene

    # 读取 poses.json 获取相机定义
    scene_dir = os.path.dirname(os.path.dirname(args.path))
    poses_path = os.path.join(scene_dir, "work", "poses.json")

    print(f"Loading poses from: {poses_path}")
    cameras = setup_cameras_from_poses(scene, poses_path)
    print(f"Loaded {len(cameras)} cameras")

    # 获取路径配置
    path_config = config.get("camera_path", {})
    path_type = path_config.get("type", "circle")
    center = path_config.get("center", [0.0, 0.0, 1.6])
    radius = path_config.get("radius", 3.0)
    up = path_config.get("up", [0.0, 0.0, 1.0])
    frames = path_config.get("frames", 120)
    easing = path_config.get("easing", "smoothstep")

    # 获取输出配置
    output_config = config.get("output", {})
    out_dir = args.out_dir or output_config.get("dir", "renders/anim")
    resolution = output_config.get("resolution", [1080, 1080])
    samples = output_config.get("samples", 64)

    # 创建 pivot 和路径
    pivot = create_pivot_object("ANIM_PIVOT")
    curve = create_path_curve(path_type, center, radius, up, frames)

    # 创建动画相机
    key_poses = config.get("key_poses", [])
    anim_cam = animate_camera_path(curve, pivot, cameras, key_poses, frames, easing)
    scene.camera = anim_cam

    # 配置渲染
    setup_render(scene, resolution, samples, out_dir)

    # 渲染
    render_animation(scene, anim_cam, out_dir, args.start_frame, args.debug)

    print("Done!")


if __name__ == "__main__":
    main()
