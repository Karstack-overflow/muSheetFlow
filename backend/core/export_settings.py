"""Export templates and register mapping, kept on the server for every browser and device.

The file has the format of the settings file the export dialog saves and loads, so a
downloaded settings file can also be placed in the data directory as it is.
"""
import json
import os
from typing import Optional

from pydantic import BaseModel, field_validator

DATA_DIR = os.getenv("DATA_DIR", "../data")
SETTINGS_FILE = os.path.join(DATA_DIR, "export_settings.json")
TYPE = "musheetflow-export-settings"
VERSION = 1


class ExportSettings(BaseModel):
    filename_template: str
    folder_template: str
    default_register: str
    registers: dict[str, str]

    @field_validator("filename_template", "folder_template")
    @classmethod
    def template_length(cls, value: str) -> str:
        if len(value) > 240:
            raise ValueError("Template is longer than 240 characters")
        return value

    @field_validator("default_register")
    @classmethod
    def register_length(cls, value: str) -> str:
        if len(value) > 120:
            raise ValueError("Default register is longer than 120 characters")
        return value

    @field_validator("registers")
    @classmethod
    def register_lines(cls, registers: dict[str, str]) -> dict[str, str]:
        # Each pair must survive the dialog's "Instrument = Register" lines.
        seen = set()
        for instrument, register in registers.items():
            text = instrument + register
            if not instrument.strip() or not register.strip() or "=" in text or "\r" in text or "\n" in text:
                raise ValueError(f"Invalid register mapping: {instrument!r} = {register!r}")
            if instrument.strip().lower() in seen:
                raise ValueError(f"Instrument mapped twice: {instrument!r}")
            seen.add(instrument.strip().lower())
        return registers


def load_export_settings() -> Optional[ExportSettings]:
    """Return the saved settings, or None when none are saved or the file is unreadable."""
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("type") != TYPE or data.get("version") != VERSION:
            return None
        return ExportSettings.model_validate(data)
    except (OSError, ValueError, AttributeError):
        return None


def save_export_settings(settings: ExportSettings) -> None:
    data = {"type": TYPE, "version": VERSION, **settings.model_dump()}
    temporary = SETTINGS_FILE + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # Replacing the file at once leaves no half-written settings behind.
    os.replace(temporary, SETTINGS_FILE)
