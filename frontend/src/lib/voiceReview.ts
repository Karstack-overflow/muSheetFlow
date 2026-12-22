import type { JobResult, VoiceAssignment, VoiceGroup, VoiceReviewDraft } from "./types";

export type ReviewGroup = VoiceReviewDraft["groups"][number];

export function isOpenForReview(group: ReviewGroup) {
  return !group.excluded && group.pages.length > 0 &&
    (!group.assignment.instrument.trim() ||
      (!group.reviewed && (group.review || !!group.reviewReasons?.length)));
}

export function assignmentName(a: Partial<VoiceAssignment>) {
  return [a.instrument, a.voice, a.key].filter(Boolean).join(" ");
}

/** Options containing the typed text; those starting with it come first. */
export function matchingOptions(options: string[], typed: string) {
  const query = typed.trim().toLowerCase();
  const matches = options.filter((option) => option.toLowerCase().includes(query));
  const starts = (option: string) => option.toLowerCase().startsWith(query);
  return [...matches.filter(starts), ...matches.filter((option) => !starts(option))];
}

export function isFurtherCopy(group: ReviewGroup) {
  return (group.copy?.number ?? 1) > 1;
}

/** Pages of a group as "4" or "4–6", one-based. */
export function pageRange(group: ReviewGroup) {
  if (group.pages.length === 0) return "";
  const first = group.pages[0].page + 1;
  const last = group.pages[group.pages.length - 1].page + 1;
  return first === last ? `${first}` : `${first}–${last}`;
}

export function toReviewGroups(groups: VoiceGroup[]): ReviewGroup[] {
  return groups.map((g) => ({
    name: g.name,
    // Unresolved pages start without an instrument, so they are not sent as confirmed.
    assignment: {
      instrument: g.instrument === "Unknown_Instrument" ? "" : g.instrument,
      voice: g.voice,
      key: g.key,
      clef: g.clef ?? "",
    },
    kind: g.kind,
    labelHint: g.raw_ocr.find(Boolean)?.slice(0, 100),
    detectedInstrument: g.instrument,
    review: g.needs_review,
    reviewReasons: g.review_reasons,
    copySet: g.copy?.of,
    copy: g.copy ? { number: g.copy.number, count: g.copy.count } : undefined,
    excluded: g.kind === "cover" || g.kind === "instrument_list" || g.kind === "advertisement"
      || (g.copy?.number ?? 1) > 1,
    pages: g.pages.map((p, idx) => ({
      page: p,
      thumbnail: g.thumbnails[idx],
      inferred: g.inferred_pages?.includes(p),
      turn: g.turns[idx],
    })),
  }));
}

export function removeVoiceGroup(
  groups: ReviewGroup[],
  index: number,
  hidden: (group: ReviewGroup, all: ReviewGroup[]) => boolean,
): ReviewGroup[] | null {
  const removed = groups[index];
  const remaining = groups.filter((_, i) => i !== index);
  if (!removed.pages.length) return remaining;

  // Check visibility before removal, while collapsed copies still have their parent.
  const eligible = (group: ReviewGroup) => !group.excluded && !hidden(group, groups);
  const target = groups.slice(0, index).findLast(eligible) ?? groups.slice(index + 1).find(eligible);
  if (!target) return null;

  const pages = [...target.pages, ...removed.pages].sort((a, b) => a.page - b.page);
  return remaining.map((group) =>
    group === target ? { ...group, pages, review: true, reviewed: false } : group,
  );
}

export function hasInstrument(result: JobResult) {
  return !["", "unknown", "unknown_instrument"].includes(result.instrument.trim().toLowerCase());
}

function agreedByEvidence(result: JobResult) {
  if (result.duplicate_of || !result.assignment_source ||
      result.assignment_source === "ocr" || result.assignment_source === "conflict") {
    return false;
  }

  // Filename and folder can repeat a single filing mistake.
  const sources = new Set(result.evidence?.map((hint) => hint.origin));
  const pdfHint = sources.has("text") || sources.has("metadata") || sources.has("ocr");
  return sources.size >= 2 && pdfHint;
}

export function needsReview(result: JobResult) {
  return !result.excluded && (!hasInstrument(result) ||
    !(result.reviewed ?? (result.assignment_source === "confirmed" || agreedByEvidence(result))));
}
