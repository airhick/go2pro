import asyncio
import sys
import time
import threading
import numpy as np
import open3d as o3d

from unitree_webrtc_connect.webrtc_driver import (
    UnitreeWebRTCConnection,
    WebRTCConnectionMethod
)

# =========================
# CONFIG
# =========================
SERIAL = "B42D2000P7IC738A"

TOPIC_SWITCH = "rt/utlidar/switch"
TOPIC_STREAM = "rt/utlidar/voxel_map_compressed"


# =========================
# LIDAR DATA PARSER (GO2)
# =========================
def extract_points(msg):
    """
    Extract points from the decoded LiDAR message.
    Structure: msg["data"]["data"]["points"] (native decoder)
    """
    try:
        data = msg.get("data")
        if data is None:
            return None

        # Native decoder: data["data"]["points"]
        inner = data.get("data") if isinstance(data, dict) else None
        if isinstance(inner, dict):
            pts = inner.get("points")
            if pts is not None:
                arr = np.asarray(pts, dtype=np.float32)
                if arr.ndim == 2 and arr.shape[1] >= 3:
                    return arr[:, :3]

        # Fallback: data["points"] directly
        if isinstance(data, dict):
            pts = data.get("points")
            if pts is not None:
                arr = np.asarray(pts, dtype=np.float32)
                if arr.ndim == 2 and arr.shape[1] >= 3:
                    return arr[:, :3]

    except Exception:
        pass
    return None


# =========================
# OPEN3D VIEWER THREAD
# =========================
def open3d_viewer_thread(shared):
    """Open3D visualization in a separate thread to avoid blocking asyncio."""
    try:
        vis = o3d.visualization.Visualizer()
        ok = vis.create_window(window_name="Go2 LiDAR - Live", width=1280, height=720)
        if not ok:
            raise RuntimeError("Open3D create_window() failed")

        pcd = o3d.geometry.PointCloud()
        axis = o3d.geometry.TriangleMesh.create_coordinate_frame(size=0.5)
        vis.add_geometry(axis)
        added = False
        shared["vis_ok"] = True
        print("Open3D window ready")

        while not shared["stop"]:
            pts = shared.get("points")
            if pts is not None and len(pts) > 0:
                if len(pts) > 150_000:
                    step = max(1, len(pts) // 150_000)
                    pts = pts[::step]

                pcd.points = o3d.utility.Vector3dVector(pts.astype(np.float64))

                if not added:
                    vis.add_geometry(pcd)
                    added = True
                else:
                    vis.update_geometry(pcd)

                vis.poll_events()
                vis.update_renderer()
            else:
                vis.poll_events()
                vis.update_renderer()

            time.sleep(0.03)

        vis.destroy_window()

    except Exception as e:
        shared["vis_ok"] = False
        print(f"Open3D visualization failed: {e}")
        print("LiDAR streaming continues in console-only mode.")


# =========================
# MAIN
# =========================
async def main():
    shared = {"points": None, "stop": False, "vis_ok": None}

    # Start Open3D in separate thread
    viewer = threading.Thread(target=open3d_viewer_thread, args=(shared,), daemon=True)
    viewer.start()

    print("Connexion au robot...")

    conn = UnitreeWebRTCConnection(
        WebRTCConnectionMethod.LocalSTA,
        serialNumber=SERIAL
    )
    await conn.connect()
    print("Connecte")

    try:
        r = conn.datachannel.disableTrafficSaving(True)
        if asyncio.iscoroutine(r):
            await r
    except Exception:
        pass

    # IMPORTANT: native decoder => exploitable points
    conn.datachannel.set_decoder("native")

    conn.datachannel.pub_sub.publish_without_callback(TOPIC_SWITCH, "on")
    print("LiDAR ON")

    frames = 0
    last_log = time.time()

    def lidar_callback(msg):
        nonlocal frames, last_log
        frames += 1

        pts = extract_points(msg)
        if pts is not None and len(pts) > 0:
            shared["points"] = pts

        if time.time() - last_log > 1.0:
            last_log = time.time()
            n = 0 if shared["points"] is None else len(shared["points"])
            vis_status = "ON" if shared.get("vis_ok") else "OFF"
            print(f"[LiDAR] frames={frames} points={n} visu={vis_status}")

    conn.datachannel.pub_sub.subscribe(TOPIC_STREAM, lidar_callback)
    print(f"Subscribed: {TOPIC_STREAM}")

    try:
        await asyncio.sleep(3600)
    finally:
        shared["stop"] = True


# =========================
# ENTRY POINT
# =========================
if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped")
        sys.exit(0)
