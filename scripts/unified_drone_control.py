import sys
import os
import subprocess
import threading
import time

def launch_airsim():
    airsim_exe = r"C:\design project\AirSimNH\WindowsNoEditor\AirSimNH.exe"
    if not os.path.exists(airsim_exe):
        print(f"[ERROR] AirSim executable not found: {airsim_exe}")
        return
    print("[INFO] Launching AirSim Simulator...")
    subprocess.Popen(airsim_exe)
    time.sleep(10)

def connect_airsim():
    import airsim
    for i in range(10):
        try:
            client = airsim.MultirotorClient()
            client.confirmConnection()
            print("[INFO] Connected to AirSim server.")
            return client
        except Exception as e:
            print(f"[WARN] Connection failed ({e}), retrying...")
            time.sleep(2)
    print("[ERROR] Could not connect to AirSim server after 10 attempts.")
    sys.exit(1)

def keyboard_control(client):
    try:
        from pynput import keyboard
    except ImportError:
        print("[WARN] pynput not installed, keyboard control disabled.")
        return

    print("[KEYBOARD] WASD=move, Q/E=up/down, H=hover, ESC=land/exit")

    speed = 2
    step = 2

    def on_press(key):
        try:
            k = key.char.lower()
        except:
            if key == keyboard.Key.esc:
                client.landAsync().join()
                client.armDisarm(False)
                client.enableApiControl(False)
                print("[KEYBOARD] Landed and exiting manual control.")
                return False
            return
        actions = {
            'w': lambda: client.moveByVelocityAsync(speed, 0, 0, step).join(),
            'a': lambda: client.moveByVelocityAsync(0, -speed, 0, step).join(),
            's': lambda: client.moveByVelocityAsync(-speed, 0, 0, step).join(),
            'd': lambda: client.moveByVelocityAsync(0, speed, 0, step).join(),
            'q': lambda: client.moveByVelocityAsync(0, 0, -speed, step).join(),
            'e': lambda: client.moveByVelocityAsync(0, 0, speed, step).join(),
            'h': lambda: client.hoverAsync().join()
        }
        if k in actions:
            try:
                actions[k]()
            except Exception as e:
                print(f"[KEYBOARD] Command error: {e}")

    listener = keyboard.Listener(on_press=on_press)
    listener.start()
    listener.join()

def cli_control(client):
    print("[PROMPT] Type drone commands: takeoff, land, forward, back, left, right, up, down, hover, exit")
    speed = 2
    step = 2
    flying = True

    while flying:
        cmd = input("Enter command: ").strip().lower()
        if cmd == "takeoff":
            client.armDisarm(True)
            client.enableApiControl(True)
            client.takeoffAsync().join()
            print("[PROMPT] Drone taking off!")
        elif cmd == "land":
            client.landAsync().join()
            client.armDisarm(False)
            client.enableApiControl(False)
            print("[PROMPT] Drone landed.")
            flying = False
        elif cmd == "forward":
            client.moveByVelocityAsync(speed, 0, 0, step).join()
        elif cmd == "back":
            client.moveByVelocityAsync(-speed, 0, 0, step).join()
        elif cmd == "left":
            client.moveByVelocityAsync(0, -speed, 0, step).join()
        elif cmd == "right":
            client.moveByVelocityAsync(0, speed, 0, step).join()
        elif cmd == "up":
            client.moveByVelocityAsync(0, 0, -speed, step).join()
        elif cmd == "down":
            client.moveByVelocityAsync(0, 0, speed, step).join()
        elif cmd == "hover":
            client.hoverAsync().join()
            print("[PROMPT] Drone hovering.")
        elif cmd == "exit":
            client.landAsync().join()
            client.armDisarm(False)
            client.enableApiControl(False)
            print("[PROMPT] Disarmed and exited manual prompt control.")
            flying = False
        else:
            print("[PROMPT] Unknown command. Use: takeoff, land, forward, back, left, right, up, down, hover, exit")

def main():
    launch_airsim()
    client = connect_airsim()
    print("[INFO] You can use both keyboard controls and prompt commands at the same time.")
    print("[INFO] Focus keyboard input for WASD. Type commands in console for prompt control.")

    # Start keyboard controller as separate thread
    kbd_thread = threading.Thread(target=keyboard_control, args=(client,))
    kbd_thread.start()

    # Main thread: prompt commands
    cli_control(client)
    kbd_thread.join()

if __name__ == "__main__":
    main()
