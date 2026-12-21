import type { JobResult, VoiceReviewDraft } from "./types";

type Group = VoiceReviewDraft["groups"][number];

export function removeVoiceGroup(
  groups: Group[],
  index: number,
  hidden: (group: Group, all: Group[]) => boolean,
): Group[] | null {
  const removed = groups[index];
  const remaining = groups.filter((_, i) => i !== index);
  if (!removed.pages.length) return remaining;

  // Check visibility before removal, while collapsed copies still have their parent.
  const eligible = (group: Group) => !group.excluded && !hidden(group, groups);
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
