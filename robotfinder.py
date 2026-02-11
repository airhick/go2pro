#!/usr/bin/env python3
import asyncio
import os
import signal
import subprocess
import sys
import time
import logging
from typing import Optional, List

from unitree_webrtc_connect.webrtc_driver import (
    UnitreeWebRTCConnection,
    WebRTCConnectionMethod
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

# =========================
# CONFIG
# =========================
SERIAL = "B42D2000P7IC738A"   # ⚠️ mets ton vrai serial ici
ROBOT_IP_FALLBACK = os.environ.get("ROBOT_IP", "").strip()

NO_MSG_TIMEOUT_SEC = 6.0
RECONNECT_DELAY_SEC = 2.0

TOPIC_SWITCH = "rt/utlidar/switch"
TOPIC_STREAM = "rt/utlidar/voxel_map_compressed"

# =========================
# SCRIPTS EXISTANTS
# =========================
PY = sys.executable

ROBOTFINDER_CMD = [PY, "robotfinder.py"]
LIDAR_CMD       = [PY, "lidar_stream.py"]
VIDEO_CMD       = [PY, "display_video_channel.py"]
CONTROL_CMD     = [PY, "test1.py"]   # futur script mouvement

# =========================
def kill_proc(p: subprocess.Popen, name: str):
    if p and p.poll() is None:
        logging.warning(f"Stopping {name} (pid={p.pid})")
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        except Exception:
            pass

def start_proc(cmd: List[str], name: str) -> Optional[subprocess.Popen]:
    try:
        logging.info(f"Starting {name}: {' '.join(cmd)}")
        return subprocess.Popen(
            cmd,
            preexec_fn=os.setsid
        )
    except Exception as e:
        logging.error(f"Cannot start {name}: {e}")
        return None

async def connect_webrtc():
    conn = UnitreeWebRTCConnection(
        WebRTCConnectionMethod.LocalSTA,
        serialNumber=SERIAL
    )
    try:
        await conn.connect()
        return conn
    except Exception as e:
        if ROBOT_IP_FALLBACK:
            logging.warning("Serial discovery failed → fallback IP")
            conn = UnitreeWebRTCConnection(
                WebRTCConnectionMethod.LocalSTA,
                ip=ROBOT_IP_FALLBACK
            )
            await conn.connect()
            return conn
        raise e

async def supervisor_loop():
    lidar_proc = video_proc = control_proc = finder_proc = None

    while True:
        conn = None
        last_msg_time = 0.0

        try:
            logging.info("🔎 Searching robot on router...")
            finder_proc = start_proc(ROBOTFINDER_CMD, "ROBOTFINDER")

            logging.info("🔗 Connecting via WebRTC...")
            conn = await connect_webrtc()
            logging.info("✅ Robot connected")

            kill_proc(finder_proc, "ROBOTFINDER")
            finder_proc = None

            try:
                await conn.datachannel.disableTrafficSaving(True)
                conn.datachannel.set_decoder("native")
            except Exception:
                pass

            conn.datachannel.pub_sub.publish_without_callback(TOPIC_SWITCH, "on")

            last_msg_time = time.time()

            def heartbeat(_):
                nonlocal last_msg_time
                last_msg_time = time.time()

            conn.datachannel.pub_sub.subscribe(TOPIC_STREAM, heartbeat)

            # Lancer les scripts utiles
            lidar_proc   = start_proc(LIDAR_CMD, "LIDAR")
            video_proc   = start_proc(VIDEO_CMD, "VIDEO")
            control_proc = start_proc(CONTROL_CMD, "CONTROL")

            # Monitoring loop
            while True:
                await asyncio.sleep(0.5)

                if time.time() - last_msg_time > NO_MSG_TIMEOUT_SEC:
                    raise ConnectionError("LiDAR heartbeat lost")

        except Exception as e:
            logging.warning(f"⚠️ Connection issue: {e}")

        finally:
            kill_proc(lidar_proc, "LIDAR")
            kill_proc(video_proc, "VIDEO")
            kill_proc(control_proc, "CONTROL")
            kill_proc(finder_proc, "ROBOTFINDER")

            lidar_proc = video_proc = control_proc = finder_proc = None

            if conn:
                try:
                    await conn.disconnect()
                except Exception:
                    pass

            logging.info(f"🔄 Reconnecting in {RECONNECT_DELAY_SEC}s…")
            await asyncio.sleep(RECONNECT_DELAY_SEC)

def main():
    asyncio.run(supervisor_loop())

if __name__ == "__main__":
    main()
