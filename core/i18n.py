# -*- coding: utf-8 -*-
"""
core/i18n.py — Traduções via gettext (fallback para JSON em inglês).

Estrutura esperada:
    locales/
    ├── en/LC_MESSAGES/fastfile.mo
    ├── es/LC_MESSAGES/fastfile.mo
    ├── pt/LC_MESSAGES/fastfile.mo
    ├── ru/LC_MESSAGES/fastfile.mo
    └── en.json   (fallback)
"""
import gettext
import json
import sys
from pathlib import Path

from core.settings import get_setting

APP_NAME = "fastfile"

_current_lang: str = "en"
_translation: gettext.NullTranslations = gettext.NullTranslations()
_fallback_en: dict = {}


# ─────────────────────────────────────────────
#  Descoberta do diretório de locales
# ─────────────────────────────────────────────

def _find_locales_dir() -> "Path | None":
    # 1) PyInstaller (onefile): tudo é extraído em sys._MEIPASS
    if getattr(sys, "frozen", False):
        candidate = Path(sys._MEIPASS) / "locales"
        if candidate.exists():
            return candidate

    # 2) Instalado via pip (locales virou pacote)
    try:
        import locales as _loc
        return Path(_loc.__file__).parent
    except ImportError:
        pass

    # 3) Rodando do código-fonte
    candidate = Path(__file__).parent.parent / "locales"
    if candidate.exists():
        return candidate

    return None


# ─────────────────────────────────────────────
#  Carregamento
# ─────────────────────────────────────────────

def _load_fallback_en() -> None:
    global _fallback_en
    locales_dir = _find_locales_dir()
    if not locales_dir:
        return
    en_json = locales_dir / "en.json"
    if en_json.exists():
        try:
            _fallback_en = json.loads(en_json.read_text(encoding="utf-8"))
        except Exception:
            _fallback_en = {}


def init_i18n() -> None:
    _load_fallback_en()
    lang = get_setting("language", None) or "en"
    set_language(lang)


def set_language(lang_code: str) -> None:
    global _current_lang, _translation
    _current_lang = lang_code

    locales_dir = _find_locales_dir()
    if not locales_dir:
        _translation = gettext.NullTranslations()
        return

    try:
        _translation = gettext.translation(
            APP_NAME,
            localedir=str(locales_dir),
            languages=[lang_code],
            fallback=True,
        )
    except Exception:
        _translation = gettext.NullTranslations()


# ─────────────────────────────────────────────
#  Tradução
# ─────────────────────────────────────────────

def t(key: str, **kwargs) -> str:
    """
    Traduz uma chave. Se não houver tradução na língua atual,
    cai para o inglês (en.json); se nem isso, retorna a própria chave.
    """
    text = _translation.gettext(key)
    if text == key and _fallback_en:
        text = _fallback_en.get(key, key)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return text


def get_current_language() -> str:
    return _current_lang