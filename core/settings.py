import json
import os
from pathlib import Path

SETTINGS_FILE = Path.home() / ".fastfile" / "settings.json"

def load_settings():
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_settings(settings):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=4)

def get_setting(key, default=None):
    return load_settings().get(key, default)

def set_setting(key, value):
    s = load_settings()
    s[key] = value
    save_settings(s)
