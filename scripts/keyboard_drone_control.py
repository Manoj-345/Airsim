import sys
import os
import subprocess
import time
import threading 

def launch_airsim():
    airsim_exe = r"C:\design project\AirSimNH\WindowsNoEditor\AirSimNH.exe"
    if not os.path.exists(airsim_exe):
        print(f"[ERROR] AirSim executable not found: {airsim_exe}")
        return False
    print("[INFO] Launching AirSim Simulator...")
    subprocess.Popen(airsim_exe)
    time.sleep(10)
    return True

def connect_airsim():
    try:
        import airsim
    except ImportError:
        print("[ERROR] Package 'airsim' not installed. Run: pip install airsim")
        sys.exit(1)
    for i in range(10):
        try:
            client = airsim.MultirotorClient()
            client.confirmConnection()
            print("[INFO] Connected to AirSim server.")
            return client
        except Exception as e:
            print(f"[WARN] Connection failed ({e}), retrying ({i+1}/10)...")
            time.sleep(2)
    print("[ERROR] Could not connect to AirSim server after 10 attempts.")
    sys.exit(1)

def keyboard_control(client):
    try:
        from pynput import keyboard
    except ImportError:
        print("[ERROR] Package 'pynput' not installed. Run: pip install pynput")
        sys.exit(1)

    print("\n[CONTROL INSTRUCTIONS]")
    print("Use these keys to control the drone:")
    print("W = Forward")
    print("A = Left")
    print("S = Backward")
    print("D = Right")
    print("Q = Up    E = Down")
    print("H = Hover")
    print("Esc = Land & Exit\n")

    speed = 2
    step = 0.2

    pressed = {'w': False, 'a': False, 's': False, 'd': False, 'q': False, 'e': False}
    running = [True]

    def move_continuously():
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
        except AttributeError:
            if key == keyboard.Key.esc:
                running[0] = False
                client.landAsync().join()
                client.armDisarm(False)
                client.enableApiControl(False)
                print("[DRONE] Landed. Exiting.")
                return False
            return
        if k in pressed:
            pressed[k] = True
        elif k == 'h':
            client.hoverAsync().join()
            print("[DRONE] Hovering.")

    def on_release(key):
        try:
            k = key.char.lower()
        except:
            return
        if k in pressed:
            pressed[k] = False

    print("[DRONE] Taking off...")
    client.armDisarm(True)
    client.enableApiControl(True)
    client.takeoffAsync().join()
    print("[DRONE] Ready for keyboard control!")

    mover = threading.Thread(target=move_continuously)
    mover.start()
    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.start()
    listener.join()
    mover.join()

def main():
    print("[INFO] Starting AirSim drone keyboard controller...")
    launch_success = launch_airsim()
    if not launch_success:
        print("[INFO] Please start AirSim manually and press Enter.")
        input()
    client = connect_airsim()
    keyboard_control(client)

if __name__ == "__main__":
    main()
