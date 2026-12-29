import type { JobResult, VoiceAssignment, VoiceGroup, VoiceReviewDraft } from "./types";

export type ReviewGroup = VoiceReviewDraft["groups"][number];

/** The pages that end up in the PDF of a part. */
export function keptPages(group: ReviewGroup) {
  return group.pages.filter((page) => !page.skipped);
}

export function isExported(group: ReviewGroup) {
  return !group.excluded && keptPages(group).length > 0;
}

export function isOpenForReview(group: ReviewGroup) {
  return isExported(group) &&
    (!hasInstrument(group.assignment) ||
      (!group.reviewed && (group.review || !!group.reviewReasons?.length)));
}

/** Every included assignment with an instrument becomes confirmed on the server. */
export function groupsForSplit(groups: ReviewGroup[], acceptOpen = false) {
  const parts = groups.filter(isExported);
  return !acceptOpen && parts.some(isOpenForReview) ? null : parts;
}

export function assignmentName(a: Partial<VoiceAssignment>) {
  return [a.instrument, a.voice, a.key].filter(Boolean).join(" ");
}

/** Options containing the typed text; those starting with it come first. */
export function matchingOptions(options: string[], typed: string) {
  // "fucik" finds "Fučík" as well.
  const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const query = plain(typed.trim());
  const matches = options.filter((option) => plain(option).includes(query));
  const starts = (option: string) => plain(option).startsWith(query);
  return [...matches.filter(starts), ...matches.filter((option) => !starts(option))];
}

export function isFurtherCopy(group: ReviewGroup) {
  return (group.copy?.number ?? 1) > 1;
}

/** Open or independently edited copies need their own cards, also when resuming a draft. */
export function isHiddenCopy(group: ReviewGroup, all: ReviewGroup[], separateSets: Set<number>) {
  if (!isFurtherCopy(group) || group.copySet === undefined || separateSets.has(group.copySet)
      || isOpenForReview(group)) return false;
  const first = all.find((part) => part.copySet === group.copySet && part.copy?.number === 1);
  return !!first && (!isExported(group) || isExported(first))
    && first.name === group.name && label(first) === label(group) && first.assignment.clef === group.assignment.clef
    && first.pages.length === group.pages.length
    && first.pages.every((page, index) => !!page.skipped === !!group.pages[index].skipped);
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
      instrument: isUnknown(g.instrument) ? "" : g.instrument,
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
    excluded: ["cover", "instrument_list", "advertisement", "blank"].includes(g.kind ?? "") || (g.copy?.number ?? 1) > 1,
    pages: g.pages.map((p, idx) => ({
      page: p,
      thumbnail: g.thumbnails[idx],
      inferred: g.inferred_pages?.includes(p),
      turn: g.turns[idx],
    })),
  }));
}

/** Leave a page out of its PDF, or take it back. Copies of the same length that follow the group do the same. */
export function toggleSkipped(
  groups: ReviewGroup[], index: number, pageIndex: number, followers: Set<number>,
): ReviewGroup[] {
  const { pages } = groups[index];
  const skipped = !pages[pageIndex].skipped;
  return groups.map((group, i) =>
    i === index || (followers.has(i) && group.pages.length === pages.length)
      ? { ...group, pages: group.pages.map((page, p) => (p === pageIndex ? { ...page, skipped } : page)) }
      : group);
}

/** Start a new part at a page, right after its group. The label is a suggestion to check. */
export function splitVoiceGroup(groups: ReviewGroup[], index: number, pageIndex: number): ReviewGroup[] {
  const group = groups[index];
  return [
    ...groups.slice(0, index),
    { ...group, pages: group.pages.slice(0, pageIndex), review: true, reviewed: false },
    {
      name: group.name,
      assignment: group.assignment,
      detectedInstrument: group.detectedInstrument,
      pages: group.pages.slice(pageIndex),
      review: true,
    },
    ...groups.slice(index + 1),
  ];
}

const label = ({ assignment: a }: ReviewGroup) =>
  [a.instrument, a.voice, a.key].map((value) => value.trim().toLowerCase()).join("|");

/** Exported parts that would get the same name, by group. Copies of one print and other clefs are meant to. */
export function sameNamed(groups: ReviewGroup[]) {
  const parts = groups.filter((group) => isExported(group) && hasInstrument(group.assignment));
  return new Map(parts.flatMap((group) => {
    const clef = group.assignment.clef.trim();
    const others = parts.filter((other) => other !== group && label(other) === label(group)
      && !inSet(other, group.copySet) && (!clef || !other.assignment.clef.trim() || other.assignment.clef.trim() === clef));
    return others.length ? [[group, others] as const] : [];
  }));
}

const inSet = (group: ReviewGroup, copySet: number | undefined) =>
  copySet !== undefined && group.copySet === copySet;

/** Earlier groups this one may be a further copy of: same label and length, no other clef. */
export function copyTargets(groups: ReviewGroup[], index: number): number[] {
  const group = groups[index];
  if (!group.assignment.instrument.trim() || !group.pages.length || isFurtherCopy(group)) return [];
  return groups.slice(0, index).flatMap((other, i) => {
    const clefs = new Set([group, other].map((g) => g.assignment.clef.trim()).filter(Boolean));
    return !isFurtherCopy(other) && label(other) === label(group)
      && other.pages.length === group.pages.length && clefs.size < 2 ? [i] : [];
  });
}

/** Treat a group, with its own copies, as further copies of an earlier one. */
export function joinAsCopy(groups: ReviewGroup[], index: number, target: number): ReviewGroup[] {
  const first = groups[target];
  const source = groups[index];
  const copySet = first.copySet ?? Math.max(-1, ...groups.map((group) => group.copySet ?? -1)) + 1;
  const earlier = groups.filter((group) => group === first || inSet(group, first.copySet));
  const added = groups.filter((group) => group === source || inSet(group, source.copySet));
  const further = earlier.filter(isFurtherCopy);
  // Follow the choice made for the existing copies; by default only the first one is exported.
  const excluded = further.length ? further.some((group) => group.excluded) : true;
  const members = [...earlier, ...added];
  const otherPrint = groups.some((group) => !members.includes(group) && label(group) === label(first));

  return groups.map((group) => {
    if (!members.includes(group)) return group;
    const joined = added.includes(group);
    return {
      ...group,
      copySet,
      copy: { number: group.copy && !joined ? group.copy.number : members.indexOf(group) + 1, count: members.length },
      reviewReasons: group.reviewReasons?.filter((reason) => otherPrint || reason !== "same_label_different_prints"),
      ...(joined && {
        name: first.name, assignment: first.assignment, excluded, reviewed: true,
        pages: group.pages.map((page, i) => ({ ...page, skipped: !!first.pages[i]?.skipped })),
      }),
    };
  });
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
  const eligible = (group: ReviewGroup) => !group.excluded && !hidden(group, groups)
    && (!group.pages.length || isExported(group));
  const target = groups.slice(0, index).findLast(eligible) ?? groups.slice(index + 1).find(eligible);
  if (!target) return null;

  const pages = [...target.pages, ...removed.pages].sort((a, b) => a.page - b.page);
  return remaining.map((group) =>
    group === target ? { ...group, pages, review: true, reviewed: false } : group,
  );
}

/** Names the recognition uses for "not found". */
export const isUnknown = (name: string | undefined) =>
  ["unknown", "unknown_instrument"].includes((name ?? "").trim().toLowerCase());

export function hasInstrument(result: Pick<JobResult, "instrument">) {
  return !!result.instrument.trim() && !isUnknown(result.instrument);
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

/** Queue indices always refer to the unfiltered draft, including after a split or merge. */
export function reviewQueue(groups: ReviewGroup[], separate: Set<number>, selected: number, onlyOpen: boolean) {
  const visible = groups.flatMap((part, i) => isHiddenCopy(part, groups, separate) ? [] : [i]);
  const open = visible.filter((i) => isOpenForReview(groups[i]));
  const filtered = onlyOpen && open.length > 0;
  const rows = filtered ? open : visible;
  const active = rows.includes(selected) ? selected : (open[0] ?? rows[0] ?? -1);
  const next = open.find((i) => i > active) ?? open.find((i) => i !== active);
  return { rows, active, next, filtered, open };
}
