import airsim
from pynput import keyboard
import threading
import time

def manual_pilot():
    client = airsim.MultirotorClient()
    client.confirmConnection()
    client.enableApiControl(True)
    client.armDisarm(True)
    client.takeoffAsync().join()
    print("Manual pilot: WASD = move, Q/E = up/down, H = hover, ESC = land & exit.")

    speed = 2
    step = 0.2    # small step; smoother, avoids hover timeout

    pressed = {'w': False, 'a': False, 's': False, 'd': False, 'q': False, 'e': False}
    running = [True]

    def move_continuous():
        while running[0]:
            vx = (speed if pressed['w'] else 0) + (-speed if pressed['s'] else 0)
            vy = (speed if pressed['d'] else 0) + (-speed if pressed['a'] else 0)
            vz = (-speed if pressed['q'] else 0) + (speed if pressed['e'] else 0)
            if any(pressed.values()):
                client.moveByVelocityAsync(vx, vy, vz, step)
            time.sleep(step)

    def on_press(key):
        try:
            k = key.char.lower()
        except Exception:
            if key == keyboard.Key.esc:
                running[0] = False
                client.landAsync().join()
                client.armDisarm(False)
                client.enableApiControl(False)
                print("Landed and exiting manual control.")
                return False
            return

        if k in pressed:
            pressed[k] = True
        elif k == 'h':
            client.hoverAsync().join()
            print("Hover activated.")

    def on_release(key):
        try:
            k = key.char.lower()
        except Exception:
            return
        if k in pressed:
            pressed[k] = False

    mover = threading.Thread(target=move_continuous)
    mover.start()
    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.start()
    listener.join()
    mover.join()
