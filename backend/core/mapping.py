import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from core.part_labels import OPEN_NAMES, fold, read_label

DATA_DIR = os.getenv("DATA_DIR", "../data")
MAPPING_FILE = os.path.join(DATA_DIR, "instrument_mapping.json")

DEFAULT_MAPPING = [
    {
        "Term": "alto clarinet, altklarinette",
        "English": "Alto Clarinet",
        "Deutsch": "Altklarinette",
    },
    {
        "Term": "altsaxophon, sax alto, alto sax, alto saxophone,alt-saxophon, altsax, alt sax, saxophon alt",
        "English": "Alto Saxophone",
        "Deutsch": "Altsaxophon",
    },
    {"Term": "althorn, alto horn, cor alto, flicorno contralto", "English": "Alto Horn", "Deutsch": "Althorn"},
    {"Term": "bassflügelhorn, bass flugelhorn", "English": "Bass Flugelhorn", "Deutsch": "Bassflügelhorn"},
    {"Term": "basstrompete, bass trumpet, tromba bassa, trompette basse", "English": "Bass Trumpet", "Deutsch": "Basstrompete"},
    {"Term": "bariton, baritone, baritone horn", "English": "Baritone", "Deutsch": "Bariton"},
    {
        "Term": "sopransaxophon, soprano sax, soprano saxophone, sopran-saxophon, sopransax, sopran sax, saxophon sopran",
        "English": "Soprano Saxophone",
        "Deutsch": "Sopransaxophon",
    },
    {
        "Term": "baritonsaxophon, baritone sax, bariton saxophon, baritone saxophone, baritone saxophon, bariton-saxophon, baritonsax, bariton sax, saxophon bariton, saxophon baryton",
        "English": "Baritone Saxophone",
        "Deutsch": "Baritonsaxophon",
    },
    {
        "Term": "bass klarinette, bassklarinette, bass clarinet, clarinette basse, clarinetto basso",
        "English": "Bass Clarinet",
        "Deutsch": "Bassklarinette",
    },
    {"Term": "begleitung", "English": "Accompaniment", "Deutsch": "Begleitung"},
    {"Term": "bassoon, fagott, basson, fagotto", "English": "Bassoon", "Deutsch": "Fagott"},
    {"Term": "cymbals, becken, cymbales, piatti", "English": "Cymbals", "Deutsch": "Becken"},
    {
        "Term": "direktion, partitur, score, full score, conductor score, partition, partitura",
        "English": "Full Score",
        "Deutsch": "Partitur",
    },
    {
        "Term": "double Bass, kontrabass, contrabass, string bass, streichbass",
        "English": "Double Bass",
        "Deutsch": "Kontrabass",
    },
    {"Term": "e-bass, electric bass, bass guitar, bassgitarre", "English": "Electric Bass", "Deutsch": "E-Bass"},
    {"Term": "euphonium, eufonium", "English": "Euphonium", "Deutsch": "Euphonium"},
    {"Term": "flöte, flö., flauto, flute, fl., flûte, querflöte", "English": "Flute", "Deutsch": "Flöte"},
    {
        "Term": "flügelhorn, flicorno, flugelhorn, fluegelhorn, fluegel horn, flügel horn, flugel horn",
        "English": "Flugelhorn",
        "Deutsch": "Flügelhorn",
    },
    {"Term": "glockenspiel, chimes", "English": "Chimes", "Deutsch": "Glockenspiel"},
    # Not terms of Percussion: with one name, two drum parts of the same rhythm look like copies.
    {"Term": "grosse trommel, gr. trommel, bass drum, grosse caisse, grancassa", "English": "Bass Drum", "Deutsch": "Grosse Trommel"},
    {"Term": "kleine trommel, kl. trommel, snare drum, side drum, caisse claire, tamburo piccolo", "English": "Snare Drum", "Deutsch": "Kleine Trommel"},
    {"Term": "guitar, guitarre, gitarre", "English": "Guitar", "Deutsch": "Gitarre"},
    {"Term": "horn, hn., corno, cor, hörner, horns, waldhorn", "English": "Horn", "Deutsch": "Horn"},
    {"Term": "keyboard, keyboards", "English": "Keyboard", "Deutsch": "Keyboard"},
    {
        "Term": "klarinette, klar., clarinetto, clarinet, clarinette, cl.",
        "English": "Clarinet",
        "Deutsch": "Klarinette",
    },
    {"Term": "kornett, cornet, piston", "English": "Cornet", "Deutsch": "Kornett"},
    {"Term": "lead sheet, leadsheet", "English": "Lead Sheet", "Deutsch": "Lead Sheet"},
    {"Term": "lyra, bell lyra", "English": "Bell Lyra", "Deutsch": "Lyra"},
    {"Term": "mallets, stabspiele, mallet percussion", "English": "Mallets", "Deutsch": "Mallets"},
    {"Term": "oboe, hautbois, haut-bois", "English": "Oboe", "Deutsch": "Oboe"},
    {"Term": "pauken, timpani", "English": "Timpani", "Deutsch": "Pauken"},
    {
        "Term": "percussion, perkussion",
        "English": "Percussion",
        "Deutsch": "Percussion",
    },
    {"Term": "piano, klavier", "English": "Piano", "Deutsch": "Klavier"},
    {"Term": "piccolo, pikkolo, ottavino, petite flûte, piccolo flute, piccoloflöte, piccolo-flöte", "English": "Piccolo", "Deutsch": "Piccolo"},
    {
        "Term": "bassposaune, bass posaune, bass-posaune, bass trombone, bass-trombone, trombone basse",
        "English": "Bass Trombone",
        "Deutsch": "Bassposaune",
    },
    {"Term": "posaune, pos., trombone, trb.", "English": "Trombone", "Deutsch": "Posaune"},
    {
        "Term": "schlagzeug, drum set, drums, drumset, drum kit",
        "English": "Drum Set",
        "Deutsch": "Schlagzeug",
    },
    {"Term": "stimme", "English": "Part", "Deutsch": "Stimme"},
    {"Term": "tamburin, tambourine", "English": "Tambourine", "Deutsch": "Tamburin"},
    {"Term": "tenorhorn, flicorno tenore, tenor horn", "English": "Tenorhorn", "Deutsch": "Tenorhorn"},
    {
        "Term": "tenorsaxophon, tenor sax, tenor saxophon, tenor saxophone,tenor-saxophon, tenorsax, saxophon tenor",
        "English": "Tenor Saxophone",
        "Deutsch": "Tenorsaxophon",
    },
    {"Term": "trompete, trp., tromp., tromba, trumpet, tpt., trompette", "English": "Trumpet", "Deutsch": "Trompete"},
    {"Term": "tuba, bass, bässe, basse, basstuba", "English": "Tuba", "Deutsch": "Tuba"},
    {"Term": "vocals, vocal, gesang", "English": "Vocals", "Deutsch": "Gesang"},
    {"Term": "xylophon, xylophone", "English": "Xylophone", "Deutsch": "Xylophon"},
]

# The saved mapping holds only what differs from the built-in list: own and changed
# entries, and the built-in instruments that were deleted. Entries are told apart by
# their English name, so an instrument the defaults gain later, or a term added to an
# unchanged default, reaches saved mappings too.
_FIELDS = ("Term", "English", "Deutsch")


def _entry(entry):
    return {field: str(entry.get(field, "") or "").strip() for field in _FIELDS}


def _name(entry):
    return (entry["English"] or entry["Deutsch"] or entry["Term"]).lower()


def _sorted(mapping):
    return sorted(mapping, key=lambda x: x.get("Term", "").lower())


def _read_saved():
    """Return (own entries, names of deleted defaults) from the mapping file."""
    if not os.path.exists(MAPPING_FILE):
        return [], set()
    try:
        with open(MAPPING_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except Exception:
        return [], set()
    if isinstance(saved, list):
        # Before version 2 the file held the whole list, defaults included.
        return [_entry(e) for e in saved if isinstance(e, dict)], set()
    entries = [_entry(e) for e in saved.get("mapping", []) if isinstance(e, dict)]
    return entries, {str(name).lower() for name in saved.get("removed_defaults", [])}


def load_mapping():
    own, removed = _read_saved()
    names = {_name(entry) for entry in own}
    defaults = [
        _entry(entry) for entry in DEFAULT_MAPPING
        if _name(_entry(entry)) not in names and _name(_entry(entry)) not in removed
    ]
    return _sorted(own + defaults)


def save_mapping(mapping):
    rows = [_entry(entry) for entry in mapping if isinstance(entry, dict)]
    rows = [entry for entry in rows if any(entry.values())]
    defaults = {_name(_entry(entry)): _entry(entry) for entry in DEFAULT_MAPPING}
    names = {_name(entry) for entry in rows}
    own = [entry for entry in rows if defaults.get(_name(entry)) != entry]
    removed = sorted(name for name in defaults if name not in names)
    with TemporaryDirectory(dir=Path(MAPPING_FILE).parent) as temp:
        staged = Path(temp) / "mapping.json"
        with staged.open("w", encoding="utf-8") as file:
            json.dump({"version": 2, "mapping": _sorted(own), "removed_defaults": removed},
                      file, indent=4, ensure_ascii=False)
        os.replace(staged, MAPPING_FILE)


def add_instrument_term(term, instrument, language):
    """Extend one existing mapping, never steal a term or store a part number."""
    term = " ".join(term.split())
    if (not 2 <= len(term) <= 60 or not re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+)*\.?", term)
            or re.search(r"\b(?:I{1,3}|IV|V|Bb|Eb|Sib|Mib|Fa|[BCF])\b", term, re.I)):
        raise ValueError("Use just the instrument name")
    rows = load_mapping()
    targets = [row for row in rows if row[language].casefold() == instrument.strip().casefold()]
    if len(targets) != 1 or not instrument.strip():
        raise ValueError("Choose an existing instrument")
    target = targets[0]
    for row in rows:
        if any(fold(t.strip()) == fold(term) for t in row["Term"].split(",")):
            if row is target:
                return
            raise ValueError("Term already assigned to another instrument")
    target["Term"] = ", ".join(filter(None, [target["Term"], term]))
    if read_label([term + " 2 in C"], language, rows) != ((target[language], "2", "C"), False):
        raise ValueError("This term cannot be read unambiguously")
    save_mapping(rows)


def standardize_name(filename, target_language="English"):
    """
    Versucht, Instrument, Stimme und Tonlage aus einem Text (Dateiname oder OCR-Text) zu erkennen und
    gibt einen standardisierten Namen zurück. Ein sehr simples Beispiel.
    """
    mapping = load_mapping()
    lower_name = str(filename).lower()

    import re

    # --- Typische OCR Fehlerkorrekturen ---
    # Großes 'B' wird oft als '3' oder '8' erkannt (z.B. "3b Tuba" statt "Bb Tuba")
    lower_name = re.sub(r"\b3\s*b\b", "bb", lower_name)
    # C wird oft als Euro-Zeichen (€) erkannt
    lower_name = lower_name.replace("€", "c")

    lower_name = lower_name.replace("cc", "c")

    lower_name = lower_name.replace(">", "b")

    lower_name = lower_name.replace("ey", "eb")

    recognized_instrument = "Unknown_Instrument"
    instrument_match_span = None

    # Expandiere kommagetrennte Keys für die Suche
    search_terms = []
    for entry in mapping:
        combined_keys = entry.get("Term", "")
        targets = {
            "English": entry.get("English", ""),
            "Deutsch": entry.get("Deutsch", ""),
        }
        # Split by comma and clean up whitespace
        individual_keys = [k.strip() for k in combined_keys.split(",")]
        for single_key in individual_keys:
            if single_key:
                search_terms.append((single_key, targets))

    # Sammle alle Matches und wähle den, der im Text am frühesten beginnt.
    # Bei gleicher Startposition gewinnt der längere Term (z.B. "bass clarinet" vor "bass").
    best = None  # (open_part, start_pos, -term_length, targets, span, term)
    for term, targets in search_terms:
        match = re.search(r"(?i)\b" + re.escape(term) + r"\b", lower_name)
        if match:
            # "2. Stimme" is no instrument as long as the text names one.
            candidate = (targets["English"] in OPEN_NAMES, match.start(), -len(term), targets, match.span(), term)
            if best is None or candidate[:3] < best[:3]:
                best = candidate

    if best is not None:
        *_, targets, span, term = best
        instrument_match_span = span
        recognized_instrument = targets.get(
            target_language, targets.get("English", term)
        )

    # Stimme (1, 2, 3...) - restrict search window to be near the instrument name
    voice = ""
    search_window = lower_name
    if instrument_match_span:
        start, end = instrument_match_span
        # Nur einen Bereich von ~30 Zeichen vor und nach dem Instrumentennamen betrachten,
        # um zu verhindern, dass Seitenzahlen am Ende des Dokuments als Stimme erkannt werden.
        search_window = lower_name[max(0, start - 15) : min(len(lower_name), end + 15)]

    voice_match = re.search(r"\b([1-4]|i{1,3}|iv)\b", search_window)
    if voice_match:
        v = voice_match.group(1)
        if v == "i":
            voice = "1"
        elif v == "ii":
            voice = "2"
        elif v == "iii":
            voice = "3"
        elif v == "iv":
            voice = "4"
        else:
            voice = v

    # Tonlage (Bb, Eb, F, C...)
    key_found = ""
    key_match = re.search(r"\b(in |)(b|bb|eb|es|f|c)\b", lower_name)
    if key_match:
        found_val = key_match.group(2)
        if found_val == "es":
            found_val = "eb"
        key_found = found_val.title()

    return {"instrument": recognized_instrument, "voice": voice, "key": key_found}
