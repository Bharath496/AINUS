"""Synthetic sensor stream for demonstration only."""
import math
import random
import time
from .schemas import SensorObservation

ASSETS = [
    {"organization_id":"demo-factory","asset_id":"press-01","kind":"hydraulic_press","criticality":"high"},
    {"organization_id":"demo-factory","asset_id":"motor-02","kind":"electric_motor","criticality":"medium"},
    {"organization_id":"demo-factory","asset_id":"pump-03","kind":"centrifugal_pump","criticality":"high"},
]

def make_observation(asset=None, tick=None):
    asset = asset or ASSETS[0]
    tick = tick if tick is not None else int(time.time())
    rng = random.Random(f"{asset['asset_id']}:{tick}")
    phase = tick / 18.0
    drift = max(0.0, math.sin(phase / 3.0)) * 0.7
    event = (tick // 45) % 7 == 0 and tick % 45 < 8
    temperature = 63 + 2.5 * math.sin(phase) + rng.gauss(0, 1.1) + drift * 8
    vibration = .28 + .04 * math.sin(phase * 1.7) + rng.gauss(0, .025) + drift * .28
    pressure = 5.4 + rng.gauss(0, .12) - drift * .45
    current = 10.5 + rng.gauss(0, .35) + drift * 1.7
    if event:
        temperature += 12
        vibration += .65
        current += 2.8
    return SensorObservation(
        organization_id=asset["organization_id"], asset_id=asset["asset_id"],
        temperature=round(temperature,3), vibration=round(max(0,vibration),3),
        pressure=round(max(0,pressure),3), current=round(max(0,current),3),
        operating_hours=round(1200+(tick % 10000)*.2,2), timestamp=str(tick)
    )
