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


def benchmark(pdf, language, expected=None):
    start = perf_counter()
    analysis = analyze_pdf_voices(str(pdf), target_language=language, include_thumbnails=False)
    elapsed = perf_counter() - start
    groups = [
        {field: group[field] for field in ("instrument", "voice", "key", "pages", "kind") if field in group}
        for group in analysis["groups"]
    ]
    unknown = [page for group in analysis["groups"] if group.get("kind", "unknown") == "unknown" and group["instrument"] == "Unknown_Instrument"
               for page in group["pages"]]
    labels = Counter((g["instrument"], g["voice"], g["key"]) for g in groups
                     if g.get("kind", "part") == "part" and g["instrument"] != "Unknown_Instrument")
    report = {
        "page_count": analysis["page_count"],
        "detected_parts": [dict(zip(("instrument", "voice", "key"), label))
                           for label in labels],
        "groups": groups,
        "unknown_pages": unknown,
        "review_pages": [page for group in analysis["groups"] if group.get("needs_review")
                         for page in group["pages"]],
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
        report["manual_corrections"] = sum(a != b for a, b in zip(actual, reference))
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
