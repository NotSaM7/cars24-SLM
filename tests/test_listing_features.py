import json

from data.listing_features import equipment_tags, extract_listing_features


def test_only_enabled_equipment_from_listing_specs_is_used():
    listing = {
        "recommendations": [{"key": "Paddleshifters", "value": True}],
        "specsAndFeatures": {"all": [
            {"key": "Paddleshifters", "value": False},
            {"key": "PushButtonStart", "value": True},
            {"key": "CruiseControl", "value": "false"},
            {"key": "ParkingAssistRear", "value": "Sensor & Camera"},
        ]},
    }
    html = f"<script>self.__next_f.push([1,{json.dumps(json.dumps(listing))}])</script>"

    assert extract_listing_features(html) == ["parking_sensors", "push_button_start", "rear_camera"]


def test_feature_text_without_listing_specs_is_ignored():
    assert extract_listing_features("<p>Shop cars with paddle shifters</p>") is None


def test_alloy_wheels_require_both_axles():
    front = ("RimTypeFrontWheels", "Alloy")
    assert equipment_tags([front, ("RimTypeRearWheels", "Alloy")]) == ["alloy_wheels"]
    assert equipment_tags([front, ("RimTypeRearWheels", "Steel")]) == []
    assert equipment_tags([front]) == []


def test_camera_and_connectivity_specs_are_distinct():
    assert equipment_tags([
        ("AndroidAuto", True),
        ("AppleCarPlay", True),
        ("360DegreeCamera", True),
        ("EntertainmentDisplayScreen", True),
        ("ParkingAssistFront", "Sensor & Camera"),
    ]) == ["android_auto", "apple_carplay", "infotainment_display", "parking_sensors", "surround_view_camera"]
