"""Text normalization shared by inventory search and intent extraction."""

import re


def normalize(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def contains_phrase(text: str, phrase: str) -> bool:
    return bool(phrase) and f" {phrase} " in f" {text} "


def normalize_city(city: str) -> str:
    city = normalize(city)
    return {"gurgaon": "gurugram", "new delhi": "delhi", "bangalore": "bengaluru"}.get(city, city)


def normalize_make(make: str) -> str:
    make = normalize(make)
    return {"maruti suzuki": "maruti", "suzuki": "maruti", "vw": "volkswagen",
            "mercedes": "mercedes benz"}.get(make, make)


def normalize_model(model: str) -> str:
    model = normalize(model)
    model = re.sub(r"\b(?:wagonr|wagon r)\b", "wagon r", model)
    model = re.sub(r"\bredi\s?go\b", "redi go", model)
    return re.sub(r"\b(xuv|kuv|tuv|i|a|x) (\d+[a-z]*)\b", r"\1\2", model)
