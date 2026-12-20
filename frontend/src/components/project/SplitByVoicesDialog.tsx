import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ChevronLeft, ChevronRight, Loader2, Plus, Trash2 } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import { Button } from "../ui/button";
import { Input } from "../ui/input";
import { Checkbox } from "../ui/checkbox";
import { Label } from "../ui/label";
import { analyzeVoicesMutationOptions, mappingsQueryOptions, splitVoicesMutationOptions } from "@/lib/queries";
import { queryClient } from "@/main";
import type { VoiceAssignment, VoiceGroup } from "@/lib/types";

type LocalPage = {
  page: number;
  thumbnail?: string;
  // Attached without a heading or page number; shown so it can be checked.
  inferred?: boolean;
};

type LocalGroup = {
  name: string;
  assignment: VoiceAssignment;
  kind?: VoiceGroup['kind'];
  review?: boolean;
  // Copies of one print share copySet; further copies start excluded from the export.
  copySet?: number;
  copy?: { number: number; count: number };
  excluded?: boolean;
  pages: LocalPage[];
};

const EMPTY_ASSIGNMENT: VoiceAssignment = { instrument: "", voice: "", key: "", clef: "" };
const ASSIGNMENT_FIELDS = ["instrument", "voice", "key", "clef"] as const;

function assignmentName(a: VoiceAssignment) {
  return [a.instrument, a.voice, a.key].filter(Boolean).join(" ");
}

function isFurtherCopy(g: LocalGroup) {
  return (g.copy?.number ?? 1) > 1;
}

// Pages of a group as "4" or "4–6", one-based.
function pageRange(g: LocalGroup) {
  if (g.pages.length === 0) return "";
  const first = g.pages[0].page + 1;
  const last = g.pages[g.pages.length - 1].page + 1;
  return first === last ? `${first}` : `${first}–${last}`;
}

function toLocalGroups(groups: VoiceGroup[]): LocalGroup[] {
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
    review: g.needs_review,
    copySet: g.copy?.of,
    copy: g.copy ? { number: g.copy.number, count: g.copy.count } : undefined,
    excluded: g.kind === 'cover' || g.kind === 'instrument_list' || g.kind === 'advertisement'
      || (g.copy?.number ?? 1) > 1,
    pages: g.pages.map((p, idx) => ({
      page: p,
      thumbnail: g.thumbnails[idx],
      inferred: g.inferred_pages?.includes(p),
    })),
  }));
}

export default function SplitByVoicesDialog({
  project,
  filename,
  targetLanguage,
  open,
  onOpenChange,
}: {
  project: string;
  filename: string;
  targetLanguage: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [groups, setGroups] = useState<LocalGroup[]>([]);
  const [pageCount, setPageCount] = useState<number>(0);
  // Copy sets shown as one card per copy; all others show only their first copy.
  const [separateSets, setSeparateSets] = useState<Set<number>>(new Set());

  // A further copy hides behind the card of its first copy while that card exists.
  const hidden = (g: LocalGroup, all: LocalGroup[]) =>
    isFurtherCopy(g) && g.copySet !== undefined && !separateSets.has(g.copySet)
    && all.some((h) => h.copySet === g.copySet && h.copy?.number === 1);
  // The group and the hidden copies behind its card, which follow its name and fields.
  const withHiddenCopies = (groupIdx: number, all: LocalGroup[]) => {
    const group = all[groupIdx];
    return new Set([groupIdx, ...all.flatMap((g, i) =>
      group.copy?.number === 1 && g.copySet === group.copySet && hidden(g, all) ? [i] : [])]);
  };
  const visibleNeighbour = (groupIdx: number, direction: -1 | 1) => {
    for (let i = groupIdx + direction; i >= 0 && i < groups.length; i += direction) {
      if (!hidden(groups[i], groups)) return i;
    }
    return -1;
  };
  const toggleSeparate = (copySet: number | undefined) => {
    if (copySet === undefined) return;
    setSeparateSets((prev) => {
      const next = new Set(prev);
      if (!next.delete(copySet)) next.add(copySet);
      return next;
    });
  };

  const analyzeMutation = useMutation(analyzeVoicesMutationOptions());
  const splitMutation = useMutation(splitVoicesMutationOptions());
  const mappings = useQuery({ ...mappingsQueryOptions(), enabled: open });
  const instrumentNames = useMemo(
    () => Array.from(new Set((mappings.data ?? []).map((m) => (m as Record<string, string>)[targetLanguage] || m.English).filter(Boolean))).sort(),
    [mappings.data, targetLanguage],
  );

  useEffect(() => {
    if (!open) {
      setGroups([]);
      setPageCount(0);
      setSeparateSets(new Set());
      return;
    }
    analyzeMutation.mutate(
      { projectName: project, filename, targetLanguage },
      {
        onSuccess: (data) => {
          setGroups(toLocalGroups(data.groups));
          setPageCount(data.page_count);
        },
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, project, filename, targetLanguage]);

  const movePage = (groupIdx: number, pageIdx: number, direction: -1 | 1) => {
    const target = visibleNeighbour(groupIdx, direction);
    if (target < 0) return;
    setGroups((prev) => {
      const next = prev.map((g) => ({ ...g, pages: [...g.pages] }));
      const [moved] = next[groupIdx].pages.splice(pageIdx, 1);
      next[target].pages.push(moved);
      next[target].pages.sort((a, b) => a.page - b.page);
      return next;
    });
  };

  // Export all copies of a print, or again only the first one.
  const toggleCopies = (copySet: number | undefined) => {
    setGroups((prev) => {
      const extras = prev.filter((g) => g.copySet === copySet && (g.copy?.number ?? 1) > 1);
      const exclude = !extras.some((g) => g.excluded);
      return prev.map((g) =>
        g.copySet === copySet && (g.copy?.number ?? 1) > 1 ? { ...g, excluded: exclude } : g,
      );
    });
  };

  const renameGroup = (groupIdx: number, name: string) => {
    setGroups((prev) => {
      const targets = withHiddenCopies(groupIdx, prev);
      return prev.map((g, i) => (targets.has(i) ? { ...g, name } : g));
    });
  };

  const assignField = (groupIdx: number, field: keyof VoiceAssignment, value: string) => {
    setGroups((prev) => {
      const targets = withHiddenCopies(groupIdx, prev);
      return prev.map((g, i) => {
      if (!targets.has(i)) return g;
      const assignment = { ...g.assignment, [field]: value };
      // Keep a generated name in step with the fields; a custom name stays as typed.
      const followsFields = g.name === assignmentName(g.assignment) || g.name === "Unknown" || !g.name.trim();
      return { ...g, assignment, name: followsFields ? assignmentName(assignment) || g.name : g.name };
      });
    });
  };

  const addGroup = () => {
    setGroups((prev) => [...prev, { name: `Voice ${prev.length + 1}`, assignment: EMPTY_ASSIGNMENT, pages: [] }]);
  };

  const removeGroup = (groupIdx: number) => {
    setGroups((prev) => {
      const next = prev.map((g) => ({ ...g, pages: [...g.pages] }));
      const removed = next.splice(groupIdx, 1)[0];
      if (removed.pages.length > 0) {
        const fallbackIdx = groupIdx > 0 ? groupIdx - 1 : 0;
        if (next.length === 0) {
          next.push({ name: removed.name, assignment: removed.assignment, pages: removed.pages });
        } else {
          next[fallbackIdx].pages.push(...removed.pages);
          next[fallbackIdx].pages.sort((a, b) => a.page - b.page);
        }
      }
      return next;
    });
  };

  const validation = useMemo(() => {
    const nonEmpty = groups.filter((g) => g.pages.length > 0);
    if (!nonEmpty.some((g) => !g.excluded)) return { ok: false, message: t("voiceSplit.validationEmpty") };
    const assigned = new Set<number>();
    let duplicate = false;
    nonEmpty.forEach((g) => {
      g.pages.forEach((p) => {
        if (assigned.has(p.page)) duplicate = true;
        assigned.add(p.page);
      });
    });
    if (duplicate) return { ok: false, message: t("voiceSplit.validationDuplicates") };
    const orphanCount = pageCount - assigned.size;
    if (orphanCount > 0) {
      return { ok: false, message: t("voiceSplit.validationOrphans", { count: orphanCount }) };
    }
    return { ok: true, message: "" };
  }, [groups, pageCount, t]);

  const handleSplit = () => {
    const payload = groups
      .filter((g) => g.pages.length > 0 && !g.excluded)
      .map((g) => ({
        name: g.name.trim() || "Voice",
        pages: g.pages.map((p) => p.page),
        // The server ignores an assignment without instrument; the export job then suggests one by OCR.
        assignment: Object.fromEntries(
          ASSIGNMENT_FIELDS.map((field) => [field, g.assignment[field].trim()]),
        ) as VoiceAssignment,
      }));
    splitMutation.mutate(
      {
        projectName: project,
        filename,
        groups: payload,
      },
      {
        onSuccess: (data) => {
          queryClient.invalidateQueries({ queryKey: ["project-files", project] });
          toast.success(t("voiceSplit.success", { count: data.created_files.length }));
          onOpenChange(false);
        },
      },
    );
  };

  const isAnalyzing = analyzeMutation.isPending;
  const isSplitting = splitMutation.isPending;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-5xl max-h-[90vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle>{t("voiceSplit.title", { filename })}</DialogTitle>
          <DialogDescription>{t("voiceSplit.description")}</DialogDescription>
        </DialogHeader>

        <div className="flex-1 overflow-y-auto -mx-4 px-4 py-2">
          {isAnalyzing ? (
            <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              {t("voiceSplit.analyzing")}
            </div>
          ) : groups.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              {t("voiceSplit.noGroups")}
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {groups.map((group, gIdx) => {
                if (hidden(group, groups)) return null;
                const collapsedCopies = group.copy?.number === 1 && group.copySet !== undefined
                  && !separateSets.has(group.copySet)
                  ? groups.filter((g) => g.copySet === group.copySet && hidden(g, groups))
                  : [];
                return (
                <div
                  key={gIdx}
                  className="rounded-lg border bg-card p-3 flex flex-col gap-2"
                >
                  <div className="flex items-center gap-2">
                    <Input
                      value={group.name}
                      onChange={(e) => renameGroup(gIdx, e.target.value)}
                      placeholder={t("voiceSplit.groupNamePlaceholder")}
                      className="flex-1"
                    />
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => removeGroup(gIdx)}
                      aria-label={t("voiceSplit.removeGroup")}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                  <div className="grid grid-cols-[minmax(140px,2fr)_1fr_1fr_1fr] gap-2">
                    {ASSIGNMENT_FIELDS.map((field) => (
                      <Input
                        key={field}
                        aria-label={t(`voiceSplit.fields.${field}`)}
                        placeholder={t(`voiceSplit.fields.${field}`)}
                        value={group.assignment[field]}
                        list={field === "instrument" ? "voice-split-instruments" : undefined}
                        onChange={(e) => assignField(gIdx, field, e.target.value)}
                      />
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
                    {!group.excluded && !group.assignment.instrument.trim() && (
                      <span className="text-destructive">{t("voiceSplit.unconfirmed")}</span>
                    )}
                    {group.kind && group.kind !== "part" && <span>{t(`voiceSplit.kinds.${group.kind}`)}</span>}
                    {group.review && <span>{t("voiceSplit.needsReview")}</span>}
                    {group.copy && (collapsedCopies.length > 0 ? (
                      <span>
                        {t("voiceSplit.copies", { count: collapsedCopies.length + 1 })}
                        {" · "}
                        {t("voiceSplit.furtherCopyPages", { pages: collapsedCopies.map(pageRange).join(", ") })}
                      </span>
                    ) : (
                      <span>{t("voiceSplit.copy", { number: group.copy.number, count: group.copy.count })}</span>
                    ))}
                    {group.copy?.number === 1 && (
                      <Button variant="outline" size="sm" onClick={() => toggleSeparate(group.copySet)}>
                        {collapsedCopies.length > 0 ? t("voiceSplit.showCopies") : t("voiceSplit.joinCopies")}
                      </Button>
                    )}
                    {group.copy?.number === 1 && (
                      <Button variant="outline" size="sm" onClick={() => toggleCopies(group.copySet)}>
                        {groups.some((g) => g.copySet === group.copySet && g.excluded)
                          ? t("voiceSplit.exportAllCopies")
                          : t("voiceSplit.exportOneCopy")}
                      </Button>
                    )}
                    <Label>
                      <Checkbox
                        checked={!group.excluded}
                        onCheckedChange={(checked) => setGroups((current) => current.map((g, index) =>
                          index === gIdx ? { ...g, excluded: checked !== true } : g,
                        ))}
                      />
                      {t("voiceSplit.includeGroup")}
                    </Label>
                  </div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-4">
                    {group.pages.map((p, pIdx) => (
                      <div
                        key={p.page}
                        className="flex flex-col items-center gap-1 rounded-md border bg-background p-2"
                      >
                        {p.thumbnail ? (
                          <img
                            src={p.thumbnail}
                            alt={t("voiceSplit.page", { n: p.page + 1 })}
                            className="h-64 w-full rounded-sm border bg-white object-contain"
                          />
                        ) : (
                          <div className="flex h-64 w-full items-center justify-center rounded-sm border bg-muted text-sm text-muted-foreground">
                            {p.page + 1}
                          </div>
                        )}
                        <span className="text-xs text-muted-foreground">
                          {t("voiceSplit.page", { n: p.page + 1 })}
                        </span>
                        {p.inferred && (
                          <span className="text-center text-xs text-muted-foreground">
                            {t("voiceSplit.inferredPage")}
                          </span>
                        )}
                        <div className="flex gap-0.5">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            disabled={visibleNeighbour(gIdx, -1) < 0}
                            onClick={() => movePage(gIdx, pIdx, -1)}
                            aria-label={t("voiceSplit.moveLeft")}
                          >
                            <ChevronLeft className="size-3.5" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            disabled={visibleNeighbour(gIdx, 1) < 0}
                            onClick={() => movePage(gIdx, pIdx, 1)}
                            aria-label={t("voiceSplit.moveRight")}
                          >
                            <ChevronRight className="size-3.5" />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
                );
              })}
              <datalist id="voice-split-instruments">
                {instrumentNames.map((name) => <option key={name} value={name} />)}
              </datalist>
              <Button variant="outline" onClick={addGroup} className="self-start">
                <Plus className="size-4" /> {t("voiceSplit.addGroup")}
              </Button>
            </div>
          )}
        </div>

        {!validation.ok && !isAnalyzing && groups.length > 0 && (
          <p className="text-xs text-destructive">{validation.message}</p>
        )}

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={isSplitting}
          >
            {t("voiceSplit.cancel")}
          </Button>
          <Button
            onClick={handleSplit}
            disabled={isAnalyzing || isSplitting || !validation.ok}
          >
            {isSplitting ? (
              <>
                <Loader2 className="size-4 animate-spin" /> {t("voiceSplit.splitting")}
              </>
            ) : (
              t("voiceSplit.split")
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
