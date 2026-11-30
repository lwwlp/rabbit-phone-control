"""Application-folder JSON configuration shared by source and packaged builds."""
from __future__ import annotations

import configparser
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
CONFIG_FILE = APP_DIR / "config.json"
APP_VERSION = "2.82"
_ALLOWED_GLASS_STYLES = {"liquid", "aurora", "frost"}
_FALLBACK_DEFAULTS = {
    "schema_version": 1,
    "SCRCPY_PATH": "scrcpy/scrcpy.exe",
    "ADB_PATH": "scrcpy/adb.exe",
    "ADB_TIMEOUT": 5,
    "DEVICE_MAP": {},
    "GLASS_STYLE": "liquid",
}


def _default_config() -> dict[str, Any]:
    candidates = [
        APP_DIR / "config.default.json",
        Path(getattr(sys, "_MEIPASS", APP_DIR)) / "config.default.json",
    ]
    for candidate in candidates:
        try:
            loaded = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return {**_FALLBACK_DEFAULTS, **loaded}
        except (OSError, ValueError):
            continue
    return dict(_FALLBACK_DEFAULTS)


DEFAULT_CONFIG = _default_config()
CONFIG_WARNING = ""


def save_config(config: dict[str, Any]) -> None:
    """Atomically save settings beside the executable; never use a profile fallback."""
    payload = {**DEFAULT_CONFIG, **config}
    payload["schema_version"] = 1
    if not isinstance(payload.get("DEVICE_MAP"), dict):
        raise ValueError("DEVICE_MAP 必须是 JSON 对象")
    if payload.get("GLASS_STYLE") not in _ALLOWED_GLASS_STYLES:
        raise ValueError("GLASS_STYLE 不是支持的主题")

    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    if CONFIG_WARNING and CONFIG_FILE.exists():
        backup = CONFIG_FILE.with_name("config.json.invalid.bak")
        if not backup.exists():
            shutil.copy2(CONFIG_FILE, backup)

    temporary = CONFIG_FILE.with_name("config.json.tmp")
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, CONFIG_FILE)
    finally:
        if temporary.exists():
            temporary.unlink()


def _migrate_legacy_theme(config: dict[str, Any]) -> bool:
    if "GLASS_STYLE" in config:
        return False
    legacy_file = APP_DIR / "appearance.ini"
    if not legacy_file.is_file():
        return False
    parser = configparser.ConfigParser()
    try:
        parser.read(legacy_file, encoding="utf-8")
        style = parser.get("General", "glass_style", fallback="liquid")
    except (OSError, configparser.Error):
        style = "liquid"
    config["GLASS_STYLE"] = style if style in _ALLOWED_GLASS_STYLES else "liquid"
    return True


def load_config() -> dict[str, Any]:
    global CONFIG_WARNING
    defaults = _default_config()
    if CONFIG_FILE.exists():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("配置文件顶层必须是 JSON 对象")
            config = {**defaults, **raw}
            if not isinstance(config.get("DEVICE_MAP"), dict):
                raise ValueError("DEVICE_MAP 必须是 JSON 对象")
            clean_map = {}
            for device_id, alias in config["DEVICE_MAP"].items():
                if not isinstance(device_id, str) or not isinstance(alias, str):
                    raise ValueError("设备序列号和名称都必须是文字")
                device_id, alias = device_id.strip(), alias.strip()
                if not device_id or not alias or len(alias) > 64:
                    raise ValueError("设备序列号不能为空，名称须为 1–64 个字符")
                clean_map[device_id] = alias
            config["DEVICE_MAP"] = clean_map
            needs_style_migration = "GLASS_STYLE" not in raw
            if needs_style_migration:
                config.pop("GLASS_STYLE", None)
            if config.get("GLASS_STYLE") not in _ALLOWED_GLASS_STYLES:
                config["GLASS_STYLE"] = defaults["GLASS_STYLE"]
            if needs_style_migration:
                _migrate_legacy_theme(config)
            if needs_style_migration:
                config.setdefault("GLASS_STYLE", defaults["GLASS_STYLE"])
                save_config(config)
                legacy_file = APP_DIR / "appearance.ini"
                backup = APP_DIR / "appearance.ini.migrated"
                if legacy_file.exists() and not backup.exists():
                    legacy_file.replace(backup)
            return config
        except (OSError, ValueError, TypeError) as exc:
            CONFIG_WARNING = f"配置文件读取失败，已使用默认设置：{exc}"
            return dict(defaults)

    config = dict(defaults)
    legacy_file = APP_DIR / "appearance.ini"
    if legacy_file.exists():
        config.pop("GLASS_STYLE", None)
    config.pop("GLASS_STYLE", None)
    _migrate_legacy_theme(config)
    try:
        save_config(config)
        legacy_file = APP_DIR / "appearance.ini"
        backup = APP_DIR / "appearance.ini.migrated"
        if legacy_file.exists() and not backup.exists():
            legacy_file.replace(backup)
    except OSError as exc:
        CONFIG_WARNING = f"无法在程序目录保存 config.json：{exc}"
    return config


CONFIG = load_config()
