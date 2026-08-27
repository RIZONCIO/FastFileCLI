import json
import os
from pathlib import Path
from core.settings import get_setting

LOCALES_DIR = Path(__file__).parent.parent / "locales"

_translations = {}
_current_lang = "en"

def init_i18n():
    global _current_lang, _translations
    lang = get_setting("language", None)
    if not lang:
        lang = "en"
    set_language(lang)

def set_language(lang_code):
    global _current_lang, _translations
    _current_lang = lang_code
    filepath = LOCALES_DIR / f"{lang_code}.json"
    if filepath.exists():
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                _translations = json.load(f)
        except Exception as e:
            print(f"Error loading {lang_code}.json: {e}")
            _translations = {}
    else:
        _translations = {}

def t(key, **kwargs):
    text = _translations.get(key, key)
    try:
        if kwargs:
            text = text.format(**kwargs)
    except Exception:
        pass
    return text
