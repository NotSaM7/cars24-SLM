"""Read equipment from the Cars24 listing's structured specifications."""

import json
import re
from collections.abc import Iterable


FLIGHT_PAYLOAD = re.compile(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\s*\]\)')
SPECIFICATIONS = re.compile(r'"specsAndFeatures"\s*:\s*(?=\{)')
FEATURE_BY_KEY = {
    "PushButtonStart": "push_button_start",
    "SmartKey": "smart_key",
    "SmartCardSmartKey": "smart_key",
    "KeylessEntry": "smart_key",
    "RearCamera": "rear_camera",
    "RearViewCamera": "rear_camera",
    "ReverseCamera": "rear_camera",
    "360DegreeCamera": "surround_view_camera",
    "3603DSurroundViewCameraSystem": "surround_view_camera",
    "ParkingSensors": "parking_sensors",
    "RearParkingSensors": "parking_sensors",
    "Touchscreen": "touchscreen",
    "TouchScreen": "touchscreen",
    "TouchscreenInfotainmentSystem": "touchscreen",
    "EntertainmentDisplayScreen": "infotainment_display",
    "AppleCarPlay": "apple_carplay",
    "AndroidAuto": "android_auto",
    "RearAC": "rear_ac",
    "CruiseControl": "cruise_control",
    "Paddleshifters": "paddle_shifters",
    "AirPurifier": "air_purifier",
    "AmbientLighting": "ambient_lighting",
    "SteeringMountedControls": "steering_mounted_controls",
}


def extract_listing_features(html: str) -> list[str] | None:
    """Return enabled features, or None when listing specifications are unavailable."""
    decoder = json.JSONDecoder()
    for chunk in FLIGHT_PAYLOAD.finditer(html):
        if '"specsAndFeatures' not in chunk[1]:
            continue
        payload = json.loads(chunk[1])
        for match in SPECIFICATIONS.finditer(payload):
            try:
                specs, _ = decoder.raw_decode(payload, match.end())
            except ValueError:
                continue
            items = specs.get("all")
            if not isinstance(items, list):
                continue

            return equipment_tags((item.get("key"), item.get("value")) for item in items if isinstance(item, dict))
    return None


def equipment_tags(specs: Iterable[tuple[object, object]]) -> list[str]:
    """Map confirmed equipment values to the search tags."""
    found = set()
    alloy_rims = set()
    for key, value in specs:
        if key in ("RimTypeFrontWheels", "RimTypeRearWheels") and isinstance(value, str):
            if value.strip().casefold() == "alloy":
                alloy_rims.add(key)
        if isinstance(key, str) and key in FEATURE_BY_KEY and value is True:
            found.add(FEATURE_BY_KEY[key])
        elif key in ("ParkingAssistRear", "ParkingAssistFront") and isinstance(value, str):
            equipment = {part.strip() for part in re.split(r"[&+,]", value.casefold())}
            if equipment.intersection({"sensor", "sensors", "rear sensor", "rear sensors", "front sensor", "front sensors"}):
                found.add("parking_sensors")
            if key == "ParkingAssistRear" and equipment.intersection({"camera", "rear camera"}):
                found.add("rear_camera")
    if len(alloy_rims) == 2:
        found.add("alloy_wheels")
    return sorted(found)
