"""
Test fixtures for automated unit and integration tests.
Used strictly by pytest in tests/conftest.py to verify deterministic regulatory
and domain logic (NGT diesel bans, tenure conflicts, CMVR rules).
"""

import json

MOCK_TEST_FIXTURES = [
    # Learner cars in NCR (Petrol hatchbacks, low depreciation, High liquidity)
    (
        "C24-1001", "Maruti Suzuki Wagon R LXI", 2018, "Petrol", "Manual", "Hatchback",
        48000, 375000, "Delhi", "DL-3C",
        "https://images.unsplash.com/photo-1533473359331-0135ef1b58bf?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-maruti-wagon-r-2018-cars-delhi-1001",
        "Maruti Suzuki", "Wagon R",
        80, "Excellent", 2, 1, "High",
        json.dumps(["parking_sensors"])
    ),
    (
        "C24-1002", "Hyundai Grand i10 Magna", 2017, "Petrol", "Manual", "Hatchback",
        52000, 390000, "Noida", "UP-16",
        "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-hyundai-grand-i10-2017-cars-noida-1002",
        "Hyundai", "Grand i10",
        75, "Excellent", 1, 1, "High",
        json.dumps(["parking_sensors", "rear_ac", "steering_mounted_controls"])
    ),
    (
        "C24-1003", "Maruti Suzuki Alto 800 LXI", 2019, "Petrol", "Manual", "Hatchback",
        31000, 285000, "Gurugram", "HR-26",
        "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-maruti-alto-800-2019-cars-gurgaon-1003",
        "Maruti Suzuki", "Alto 800",
        90, "Excellent", 0, 1, "High",
        json.dumps(["parking_sensors"])
    ),
    (
        "C24-1004", "Hyundai Creta 1.6 CRDi SX", 2016, "Diesel", "Manual", "SUV",
        85000, 580000, "Delhi", "DL-8C",
        "https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-hyundai-creta-2016-cars-delhi-1004",
        "Hyundai", "Creta",
        55, "Good", 3, 1, "High",
        json.dumps(["push_button_start", "smart_key", "rear_camera", "parking_sensors", "touchscreen", "rear_ac", "steering_mounted_controls"])
    ),
    (
        "C24-1005", "Toyota Fortuner 3.0 4x2 AT", 2015, "Diesel", "Automatic", "SUV",
        110000, 1150000, "Noida", "UP-16",
        "https://images.unsplash.com/photo-1533473359331-0135ef1b58bf?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-toyota-fortuner-2015-cars-noida-1005",
        "Toyota", "Fortuner",
        60, "Good", 4, 1, "High",
        json.dumps(["push_button_start", "smart_key", "rear_camera", "parking_sensors", "touchscreen", "cruise_control", "steering_mounted_controls"])
    ),
    (
        "C24-1006", "Tata Punch Adventure Rhythm", 2022, "Petrol", "Manual", "SUV",
        18000, 640000, "Faridabad", "HR-51",
        "https://images.unsplash.com/photo-1502877338535-766e1452684a?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-tata-punch-2022-cars-faridabad-1006",
        "Tata", "Punch",
        85, "Excellent", 1, 1, "Moderate",
        json.dumps(["rear_camera", "parking_sensors", "touchscreen", "steering_mounted_controls"])
    ),
    (
        "C24-1007", "Maruti Suzuki Vitara Brezza VDI", 2018, "Diesel", "Manual", "SUV",
        62000, 595000, "Delhi", "DL-4C",
        "https://images.unsplash.com/photo-1494976388531-d1058494cdd8?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-maruti-vitara-brezza-2018-cars-delhi-1007",
        "Maruti Suzuki", "Brezza",
        70, "Good", 2, 1, "High",
        json.dumps(["parking_sensors", "steering_mounted_controls"])
    ),
    (
        "C24-1008", "Honda City 1.5 V CVT", 2020, "Petrol", "Automatic", "Sedan",
        35000, 780000, "Delhi", "DL-1C",
        "https://images.unsplash.com/photo-1541348263662-e0c82661cb25?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-honda-city-2020-cars-delhi-1008",
        "Honda", "City",
        75, "Excellent", 1, 1, "High",
        json.dumps([
            "push_button_start", "smart_key", "rear_camera", "parking_sensors", "touchscreen",
            "rear_ac", "cruise_control", "paddle_shifters", "steering_mounted_controls"
        ])
    ),
    (
        "C24-1009", "Maruti Suzuki Baleno Zeta AT", 2021, "Petrol", "Automatic", "Hatchback",
        28000, 720000, "Delhi", "DL-2C",
        "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-maruti-baleno-2021-cars-delhi-1009",
        "Maruti Suzuki", "Baleno",
        85, "Excellent", 1, 1, "High",
        json.dumps([
            "push_button_start", "smart_key", "rear_camera", "parking_sensors", "touchscreen",
            "rear_ac", "steering_mounted_controls"
        ])
    ),
    (
        "C24-1010", "Mahindra Scorpio S11 4WD", 2017, "Diesel", "Manual", "SUV",
        92000, 780000, "Jaipur", "RJ-14",
        "https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-mahindra-scorpio-2017-cars-jaipur-1010",
        "Mahindra", "Scorpio",
        40, "Good", 4, 1, "Moderate",
        json.dumps(["rear_camera", "parking_sensors", "touchscreen", "cruise_control", "steering_mounted_controls"])
    ),
    (
        "C24-1011", "Maruti Suzuki Swift Dzire VXI", 2015, "Petrol", "Manual", "Sedan",
        68000, 410000, "Chandigarh", "CH-01",
        "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-maruti-swift-dzire-2015-cars-chandigarh-1011",
        "Maruti Suzuki", "Dzire",
        65, "Good", 2, 1, "High",
        json.dumps(["parking_sensors", "steering_mounted_controls"])
    ),
    (
        "C24-1012", "Tata Nexon XZ Plus", 2021, "Diesel", "Manual", "SUV",
        38000, 890000, "Lucknow", "UP-32",
        "https://images.unsplash.com/photo-1502877338535-766e1452684a?auto=format&fit=crop&w=600&q=80",
        "https://www.cars24.com/buy-used-tata-nexon-2021-cars-lucknow-1012",
        "Tata", "Nexon",
        80, "Excellent", 1, 1, "Moderate",
        json.dumps([
            "push_button_start", "smart_key", "rear_camera", "parking_sensors", "touchscreen",
            "rear_ac", "cruise_control", "air_purifier", "steering_mounted_controls"
        ])
    )
]
