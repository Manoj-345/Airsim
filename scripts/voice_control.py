import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
try:
    import airsim
    import pyttsx3
    import speech_recognition as sr
except ImportError:
    print("Voice control requirements missing. Skipping voice pilot feature.")
    raise

def voice_pilot():
    client = airsim.MultirotorClient()
    engine = pyttsx3.init()
    recognizer = sr.Recognizer()
    try:
        mic = sr.Microphone()
    except Exception as e:
        print(f"Microphone not available: {e}")
        return

    engine.say("Voice pilot is ready. Say takeoff, land, forward, back, left, right, up, down, hover.")
    engine.runAndWait()

    client.confirmConnection()
    client.enableApiControl(True)
    client.armDisarm(True)

    speed = 2
    step = 2

    running = True
    while running:
        with mic as source:
            print("Listening for voice command...")
            audio = recognizer.listen(source, phrase_time_limit=5)
        try:
            cmd = recognizer.recognize_google(audio).lower()
            print(f"Voice command: {cmd}")
            if "takeoff" in cmd:
                client.takeoffAsync().join()
                engine.say("Taking off")
            elif "land" in cmd:
                client.landAsync().join()
                engine.say("Landing")
                running = False
            elif "forward" in cmd:
                client.moveByVelocityAsync(speed, 0, 0, step).join()
            elif "back" in cmd:
                client.moveByVelocityAsync(-speed, 0, 0, step).join()
            elif "left" in cmd:
                client.moveByVelocityAsync(0, -speed, 0, step).join()
            elif "right" in cmd:
                client.moveByVelocityAsync(0, speed, 0, step).join()
            elif "up" in cmd:
                client.moveByVelocityAsync(0, 0, -speed, step).join()
            elif "down" in cmd:
                client.moveByVelocityAsync(0, 0, speed, step).join()
            elif "hover" in cmd:
                client.hoverAsync().join()
                engine.say("Hovering")
            engine.runAndWait()
        except Exception as e:
            print(f"Voice recognition error: {e}")
