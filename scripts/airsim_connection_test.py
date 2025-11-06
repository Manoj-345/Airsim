import airsim

client = airsim.MultirotorClient()
print("Waiting for AirSim connection...")
client.confirmConnection()
print("Connected!")
