"""Run the existing voice analysis locally and emit a JSON benchmark."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

from core.voice_split import analyze_pdf_voices


def _page_assignments(groups, page_count):
    assignments = [None] * page_count
    for group in groups:
        pages = tuple(group["pages"])
        if not pages or any(type(page) is not int or not 0 <= page < page_count for page in pages):
            raise ValueError("Group pages must be non-empty lists of valid zero-based page indices")
        identity = tuple(group.get(field, "") for field in ("instrument", "voice", "key"))
        for page in pages:
            if assignments[page] is not None:
                raise ValueError(f"Page {page} occurs in more than one assignment")
            assignments[page] = (identity, pages)
    return assignments


def _open_group(group):
    """Match the initial selection and open cases in the split review."""
    if group.get("kind") in {"cover", "instrument_list", "advertisement", "blank"}:
        return False
    if (group.get("copy") or {}).get("number", 1) > 1:
        return False
    missing = group["instrument"].strip().casefold() in {"", "unknown", "unknown_instrument"}
    return missing or bool(group.get("needs_review") or group.get("review_reasons"))


def benchmark(pdf, language, expected=None):
    start = perf_counter()
    analysis = analyze_pdf_voices(str(pdf), target_language=language, include_thumbnails=False)
    elapsed = perf_counter() - start
    groups = [
        {field: group[field] for field in ("instrument", "voice", "key", "clef", "pages", "kind") if field in group}
        for group in analysis["groups"]
    ]
    unknown = [page for group in analysis["groups"] if group.get("kind", "unknown") == "unknown" and group["instrument"] == "Unknown_Instrument"
               for page in group["pages"]]
    labels = Counter((g["instrument"], g["voice"], g["key"]) for g in groups
                     if g.get("kind", "part") == "part" and g["instrument"] != "Unknown_Instrument")
    open_groups = [group for group in analysis["groups"] if _open_group(group)]
    report = {
        "page_count": analysis["page_count"],
        "detected_parts": [dict(zip(("instrument", "voice", "key"), label))
                           for label in labels],
        "groups": groups,
        "unknown_pages": unknown,
        "review_group_count": len(open_groups),
        "review_pages": [page for group in open_groups for page in group["pages"]],
        "inferred_continuation_pages": [page for group in analysis["groups"]
                                        for page in group.get("inferred_pages", [])],
        "potential_duplicates": analysis.get("duplicate_candidates", [
            {**dict(zip(("instrument", "voice", "key"), label)), "group_count": count}
            for label, count in labels.items() if count > 1
        ]),
        "duration_seconds": round(elapsed, 6),
        "manual_corrections": None,
    }
    if expected is not None:
        actual = _page_assignments(groups, analysis["page_count"])
        reference = _page_assignments(expected["groups"], analysis["page_count"])
        if any(assignment is None for assignment in reference):
            raise ValueError("The reference must assign every page exactly once")
        wrong = {i for i, (a, b) in enumerate(zip(actual, reference)) if a != b}
        clefs = {page: group.get("clef", "") for group in groups for page in group["pages"]}
        for group in expected["groups"]:
            if "clef" in group:
                wrong.update(page for page in group["pages"] if clefs.get(page) != group["clef"])
        report["manual_corrections"] = len(wrong)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--language", choices=("Deutsch", "English"), default="Deutsch")
    parser.add_argument("--expected", type=Path, help="JSON reference with a groups array")
    args = parser.parse_args()
    try:
        expected = json.loads(args.expected.read_text(encoding="utf-8")) if args.expected else None
        result = benchmark(args.pdf, args.language, expected)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
