python3 - << 'PY'
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
import math

class CmdVelSequencer(Node):
    def __init__(self):
        super().__init__('go2_cmdvel_sequencer')
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)

    def send(self, vx=0.0, vy=0.0, wz=0.0, duration=0.0, hz=20):
        msg = Twist()
        msg.linear.x = float(vx)
        msg.linear.y = float(vy)
        msg.angular.z = float(wz)

        dt = 1.0 / hz
        steps = int(duration * hz)
        for _ in range(steps):
            self.pub.publish(msg)
            rclpy.spin_once(self, timeout_sec=0.0)
            time.sleep(dt)

        # stop
        self.pub.publish(Twist())
        time.sleep(0.1)

def main():
    rclpy.init()
    node = CmdVelSequencer()

    # 1) avancer 1 m (v=0.2 m/s => 5s)
    v = 0.2
    node.send(vx=v, duration=1.0 / v)

    # 2) tourner à gauche 30° (w=0.5 rad/s => ~1.05s)
    w = 0.5
    node.send(wz=+w, duration=(math.pi/6) / w)

    node.pub.publish(Twist())  # stop safety
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
PY
