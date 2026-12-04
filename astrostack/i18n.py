"""Translations (English source text, German catalog).

The code is written in English. User-facing text goes through ``tr("English text", name=value)``; with German
selected the catalog ``locale/de.json`` (English text → German text) supplies the translation. Missing entries
fall back to English, so nothing ever breaks because of a gap in the catalog.

The browser UI uses the same catalog (``/i18n.js`` sets ``window.B2_I18N``; ``t()`` in the page).

Language: setting ``language`` – ``"en"``, ``"de"`` or ``""`` (automatic: the system language, German for
``de_*``, otherwise English). ``B2_LANG`` overrides it (tests, development).
"""
from __future__ import annotations

import json
import locale
import os
import sys
import threading

LANGUAGES = {"en": "English", "de": "Deutsch"}
HERE = os.path.dirname(os.path.abspath(__file__))
_lock = threading.Lock()
_catalogs: dict[str, dict[str, str]] = {}
_current: list[str] = []                     # cached language; reset by ``set_language``


def system_language() -> str:
    """Language of the operating system's user interface: ``de`` or ``en``."""
    code = ""
    if sys.platform == "win32":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = locale.windows_locale.get(lcid, "")
        except Exception:  # noqa: BLE001
            code = ""
    if not code:
        for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
            if os.environ.get(var):
                code = os.environ[var]
                break
    if not code:
        try:
            code = locale.getlocale()[0] or ""
        except Exception:  # noqa: BLE001
            code = ""
    return "de" if code.lower().startswith(("de", "german")) else "en"


def resolve(setting: str | None) -> str:
    """Setting value → language code actually used."""
    env = (os.environ.get("B2_LANG") or "").strip().lower()
    if env in LANGUAGES:
        return env
    s = (setting or "").strip().lower()
    return s if s in LANGUAGES else system_language()


def language() -> str:
    """Current UI language (from the settings, cached)."""
    env = (os.environ.get("B2_LANG") or "").strip().lower()
    if env in LANGUAGES:
        return env
    with _lock:
        if _current:
            return _current[0]
    try:
        from .settings import Settings
        lang = resolve(Settings.load().language)
    except Exception:  # noqa: BLE001 – broken settings must never break messages
        lang = resolve("")
    with _lock:
        _current[:] = [lang]
    return lang


def set_language(setting: str | None) -> str:
    """After the settings changed: use this language from now on. → language code"""
    lang = resolve(setting)
    with _lock:
        _current[:] = [lang]
    return lang


def catalog(lang: str) -> dict[str, str]:
    """English text → translation for ``lang`` (empty for English)."""
    if lang == "en":
        return {}
    with _lock:
        if lang not in _catalogs:
            try:
                with open(os.path.join(HERE, "locale", lang + ".json"), encoding="utf-8") as fh:
                    _catalogs[lang] = json.load(fh)
            except (OSError, ValueError):
                _catalogs[lang] = {}
        return _catalogs[lang]


def tr(text: str, lang: str | None = None, **values) -> str:
    """Translate ``text`` and fill ``{name}`` placeholders from ``values``."""
    out = catalog(lang or language()).get(text, text)
    if values:
        try:
            out = out.format(**values)
        except (KeyError, IndexError, ValueError):
            out = text.format(**values)
    return out


def script(lang: str | None = None) -> str:
    """JavaScript for the browser UI: language and catalog."""
    lang = lang or language()
    return "window.B2_I18N=%s;" % json.dumps({"lang": lang, "languages": LANGUAGES, "strings": catalog(lang)},
                                             ensure_ascii=False, separators=(",", ":"))
