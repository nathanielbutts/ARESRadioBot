"""Validate the Phase 1 subset of the project configuration."""
import re
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml


@dataclass
class Settings:
    instance_id: str
    area: dict
    exercise: bool
    root: Path
    database: str
    disk_limit: int
    health_interval: int
    input: str
    device: str
    receiver_id: str
    frequency_hz: int
    pre_roll_ms: int
    hang_ms: int
    max_segment_seconds: int
    squelch_rms: int
    max_zero_crossing_ratio: float


def section(value, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a mapping")
    return value


def nonempty(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def integer(value, name, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{name} must be an integer between {lower} and {upper}")
    return value


def load_config(path):
    config = section(yaml.safe_load(path.read_text()), "config")
    area = section(config.get("area"), "area")
    runtime = section(config.get("runtime"), "runtime")
    radio = section(config.get("radio"), "radio")
    mqtt = section(config.get("mqtt", {}), "mqtt")
    if config.get("bot") != "ARESRadioBot" or radio.get("mode") != "FM":
        raise ValueError("Phase 1 requires bot: ARESRadioBot and radio.mode: FM")
    if any(value is not False for value in (radio.get("transmit_enabled", False),
                                             mqtt.get("enabled", False),
                                             runtime.get("public_output_enabled", False))):
        raise ValueError("Transmit, MQTT and public output settings must be false")
    exercise = runtime.get("exercise_mode")
    if type(exercise) is not bool:
        raise ValueError("runtime.exercise_mode must be true or false")
    input_type = radio.get("input")
    if input_type not in ("fixture", "alsa"):
        raise ValueError("radio.input must be fixture or alsa")
    if input_type == "fixture" and not exercise:
        raise ValueError("Fixture replay requires runtime.exercise_mode: true")
    device = nonempty(radio.get("audio_device", ""), "radio.audio_device") if input_type == "alsa" else ""
    if device.startswith("REPLACE_"):
        raise ValueError("Select an ALSA receive device with the devices command")

    county_fips = area.get("county_fips", [])
    if not isinstance(county_fips, list) or any(
        not isinstance(code, str) or not re.fullmatch(r"[0-9]{5}", code) for code in county_fips
    ) or len(county_fips) != len(set(county_fips)):
        raise ValueError("area.county_fips must contain unique five-digit strings")
    timezone = nonempty(area.get("timezone"), "area.timezone")
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"Unknown IANA time zone: {timezone}") from error

    base = path.resolve().parent
    data_dir = (base / nonempty(runtime.get("data_dir"), "runtime.data_dir")).resolve()
    database = (base / nonempty(runtime.get("database"), "runtime.database")).resolve()
    if database.parent != data_dir or database.suffix != ".sqlite3":
        raise ValueError("runtime.database must name a .sqlite3 file directly in runtime.data_dir")

    pre_roll = integer(radio.get("pre_roll_ms"), "radio.pre_roll_ms", 0, 10_000)
    hang = integer(radio.get("hang_ms"), "radio.hang_ms", 20, 10_000)
    max_segment = integer(radio.get("max_segment_seconds"), "radio.max_segment_seconds", 1, 300)
    if pre_roll % 20 or hang % 20 or pre_roll >= max_segment * 1000:
        raise ValueError("Pre-roll and hang must use 20 ms steps, with pre-roll shorter than the segment limit")
    crossing_ratio = radio.get("max_zero_crossing_ratio")
    if type(crossing_ratio) not in (float, int) or not 0 < crossing_ratio <= 1:
        raise ValueError("radio.max_zero_crossing_ratio must be greater than 0 and at most 1")

    return Settings(
        instance_id=nonempty(config.get("instance_id"), "instance_id"),
        area={
            "area_id": nonempty(area.get("area_id"), "area.area_id"),
            "label": nonempty(area.get("label"), "area.label"),
            "county_fips": county_fips,
            "location_basis": "receiver",
        },
        exercise=exercise,
        root=data_dir / ("exercise" if exercise else "live"),
        database=database.name,
        disk_limit=integer(runtime.get("disk_limit_mb"), "runtime.disk_limit_mb", 1, 1_048_576) * 1024**2,
        health_interval=integer(runtime.get("health_interval_seconds"), "runtime.health_interval_seconds", 1, 3600),
        input=input_type,
        device=device,
        receiver_id=nonempty(radio.get("receiver_id"), "radio.receiver_id"),
        frequency_hz=integer(radio.get("frequency_hz"), "radio.frequency_hz", 1, 10**12),
        pre_roll_ms=pre_roll,
        hang_ms=hang,
        max_segment_seconds=max_segment,
        squelch_rms=integer(radio.get("squelch_rms"), "radio.squelch_rms", 1, 32_767),
        max_zero_crossing_ratio=crossing_ratio,
    )
