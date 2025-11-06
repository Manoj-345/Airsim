import math
import os

def quaternion_to_yaw(w, x, y, z):
    t3 = +2.0 * (w * z + x * y)
    t4 = +1.0 - 2.0 * (y * y + z * z)
    yaw = math.degrees(math.atan2(t3, t4))
    return yaw

def distance(p1, p2):
    return math.sqrt((p1.x_val - p2.x_val)**2 +
                     (p1.y_val - p2.y_val)**2 +
                     (p1.z_val - p2.z_val)**2)

def get_data_path(filename):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", filename)
