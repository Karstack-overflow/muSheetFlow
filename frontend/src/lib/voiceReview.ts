import type { VoiceReviewDraft } from "./types";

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
