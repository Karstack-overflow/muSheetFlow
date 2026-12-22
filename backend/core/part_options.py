"""Transpositions and clefs offered in the reviews, kept on the server like the instruments."""
import json
import os

from pydantic import BaseModel, ConfigDict, Field, field_validator

DATA_DIR = os.getenv("DATA_DIR", "../data")
OPTIONS_FILE = os.path.join(DATA_DIR, "part_options.json")


class Clef(BaseModel):
    """A clef by its name in both output languages."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    Deutsch: str = Field(min_length=1, max_length=50)
    English: str = Field(min_length=1, max_length=50)


class PartOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    keys: list[str] = Field(max_length=100)
    clefs: list[Clef] = Field(max_length=100)

    @field_validator("keys")
    @classmethod
    def check_keys(cls, keys):
        if any(not key or len(key) > 50 for key in keys):
            raise ValueError("A transposition needs 1 to 50 characters")
        if len({key.casefold() for key in keys}) < len(keys):
            raise ValueError("A transposition is listed twice")
        return keys

    @field_validator("clefs")
    @classmethod
    def check_clefs(cls, clefs):
        for language in ("Deutsch", "English"):
            if len({getattr(clef, language).casefold() for clef in clefs}) < len(clefs):
                raise ValueError("A clef is listed twice")
        return clefs


DEFAULT_OPTIONS = PartOptions(
    keys=["C", "Bb", "Eb", "F", "A", "Ab", "D", "Db", "G"],
    clefs=[
        Clef(Deutsch="Violinschlüssel", English="Treble Clef"),
        Clef(Deutsch="Bassschlüssel", English="Bass Clef"),
        Clef(Deutsch="Altschlüssel", English="Alto Clef"),
        Clef(Deutsch="Tenorschlüssel", English="Tenor Clef"),
        Clef(Deutsch="Schlagzeugschlüssel", English="Percussion Clef"),
    ],
)


def load_part_options() -> PartOptions:
    """The saved lists, or the built-in ones when none are saved or the file is unreadable."""
    try:
        with open(OPTIONS_FILE, encoding="utf-8") as file:
            return PartOptions.model_validate_json(file.read())
    except (OSError, ValueError):
        return DEFAULT_OPTIONS


def save_part_options(options: PartOptions) -> None:
    temporary = OPTIONS_FILE + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(options.model_dump(), file, indent=2, ensure_ascii=False)
        file.write("\n")
    os.replace(temporary, OPTIONS_FILE)
