import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ChevronLeft, ChevronRight, Loader2, Plus, Trash2, ZoomIn } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import PartAssignmentInput from "../PartAssignmentInput";
import VoicePagePreview from "./VoicePagePreview";
import { VOICES } from "@/lib/constants";
import RememberTerm from "../RememberTerm";
import { Button } from "../ui/button";
import { Input } from "../ui/input";
import { Checkbox } from "../ui/checkbox";
import { Label } from "../ui/label";
import { Progress, ProgressLabel } from "../ui/progress";
import { analyzeVoicesMutationOptions, mappingsQueryOptions, splitVoicesMutationOptions, voiceAnalysisProgressOptions } from "@/lib/queries";
import { queryClient } from "@/main";
import { api } from "@/lib/api";
import { removeVoiceGroup } from "@/lib/voiceReview";
import type { VoiceAssignment, VoiceGroup, VoiceReviewDraft } from "@/lib/types";

type LocalGroup = VoiceReviewDraft["groups"][number];

function isOpenForReview(group: LocalGroup) {
  return !group.excluded && group.pages.length > 0 &&
    (!group.assignment.instrument.trim() ||
      (!group.reviewed && (group.review || !!group.reviewReasons?.length)));
}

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
    labelHint: g.raw_ocr.find(Boolean)?.slice(0, 100),
    detectedInstrument: g.instrument,
    review: g.needs_review,
    reviewReasons: g.review_reasons,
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
  const [sourceRevision, setSourceRevision] = useState("");
  const [previewPage, setPreviewPage] = useState<number | null>(null);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [saved, setSaved] = useState<{ groups: LocalGroup[]; separateSets: Set<number> } | null>(null);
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
  const { data: progress } = useQuery({
    ...voiceAnalysisProgressOptions(project, filename, analyzeMutation.variables?.progressId ?? ""),
    enabled: open && analyzeMutation.isPending && !!analyzeMutation.variables?.progressId,
  });
  const splitMutation = useMutation(splitVoicesMutationOptions());
  const saveDraft = useMutation({
    mutationFn: ({ draft }: { draft: VoiceReviewDraft; close: boolean; sets: Set<number> }) =>
      api.put(`/projects/${encodeURIComponent(project)}/files/${encodeURIComponent(filename)}/voice-draft`, draft),
    onSuccess: (_, { draft, close, sets }) => {
      setSaved({ groups: draft.groups, separateSets: sets });
      if (close && draft.groups === groups && sets === separateSets) onOpenChange(false);
      else toast.success(t("voiceSplit.draftSaved"));
    },
    onError: () => toast.error(t("voiceSplit.draftError")),
  });

  const saveReview = (close: boolean) =>
    saveDraft.mutate({
      close,
      sets: separateSets,
      draft: { source_revision: sourceRevision, page_count: pageCount, separate_sets: [...separateSets], groups },
    });

  const hasChanges = !!sourceRevision && (groups !== saved?.groups || separateSets !== saved?.separateSets);
  useEffect(() => {
    if (!open || !hasChanges) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [open, hasChanges]);
  const closeReview = () => {
    if (saveDraft.isPending || splitMutation.isPending) return;
    if (hasChanges) saveReview(true);
    else onOpenChange(false);
  };
  const mappings = useQuery({ ...mappingsQueryOptions(), enabled: open });
  const instrumentNames = useMemo(
    () => Array.from(new Set((mappings.data ?? []).map((m) => (m as Record<string, string>)[targetLanguage] || m.English).filter(Boolean))).sort(),
    [mappings.data, targetLanguage],
  );

  useEffect(() => {
    if (!open) return;
    let current = true;
    // getRandomValues also works on HTTP when the app is opened on the local network.
    const progressId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
    analyzeMutation.mutate(
      { projectName: project, filename, targetLanguage, progressId },
      {
        onSuccess: (data) => {
          if (!current) return;
          const draft = "draft" in data ? data.draft : null;
          const nextGroups = "draft" in data ? data.draft.groups : toLocalGroups(data.groups);
          const nextSeparateSets = new Set(draft?.separate_sets);
          setSaved({ groups: nextGroups, separateSets: nextSeparateSets });
          setGroups(nextGroups);
          setSeparateSets(nextSeparateSets);
          setPageCount("draft" in data ? data.draft.page_count : data.page_count);
          setSourceRevision("draft" in data ? data.draft.source_revision : data.source_revision);
          setOnlyOpen(false);
          if (draft) toast.success(t("voiceSplit.draftResumed"));
        },
      },
    );
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, project, filename, targetLanguage]);

  // Show the full sequence before moving pages or merging a removed group.
  const movePage = (groupIdx: number, pageIdx: number, direction: -1 | 1) => {
    const target = visibleNeighbour(groupIdx, direction);
    if (target < 0) return;
    setGroups((prev) => {
      const next = prev.map((g) => ({ ...g, pages: [...g.pages] }));
      const [moved] = next[groupIdx].pages.splice(pageIdx, 1);
      next[target].pages.push(moved);
      for (const index of [target, groupIdx]) {
        next[index].review = true;
        next[index].reviewed = false;
      }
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
        return { ...g, reviewed: false, assignment, name: followsFields ? assignmentName(assignment) || g.name : g.name };
      });
    });
  };

  const addGroup = () => {
    setOnlyOpen(false);
    setGroups((prev) => [...prev, { name: `Voice ${prev.length + 1}`, assignment: EMPTY_ASSIGNMENT, pages: [] }]);
  };

  const removeGroup = (groupIdx: number) => {
    const next = removeVoiceGroup(groups, groupIdx, hidden);
    if (!next) {
      toast.info(t("voiceSplit.noMergeTarget"));
      return;
    }
    setGroups(next);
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
        sourceRevision,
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
  const duplicates = groups.filter(isFurtherCopy).length;
  const parts = groups.filter((group) => !group.excluded && group.pages.length > 0).length;
  const openGroups = groups.filter((group) => !hidden(group, groups) && isOpenForReview(group)).length;

  return (
    <Dialog open={open} onOpenChange={(nextOpen) => { if (!nextOpen) closeReview(); }}>
      <DialogContent className="sm:max-w-5xl max-h-[90vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle>{t("voiceSplit.title", { filename })}</DialogTitle>
          <DialogDescription>{t("voiceSplit.description")}</DialogDescription>
        </DialogHeader>

        {groups.length > 0 && (
          <div className="flex flex-wrap gap-4 text-sm">
            {t("review.summary", { pages: pageCount, parts, duplicates })}
            <Label className="flex gap-2">
              <Checkbox checked={onlyOpen} onCheckedChange={(checked) => setOnlyOpen(checked === true)} />
              {t("voiceSplit.onlyOpen", { count: openGroups })}
            </Label>
          </div>
        )}

        {onlyOpen && openGroups > 0 && (
          <p className="text-sm text-muted-foreground">{t("voiceSplit.showAllToMove")}</p>
        )}
        <div className="flex-1 overflow-y-auto -mx-4 px-4 py-2">
          {isAnalyzing ? (
            <div className="mx-auto max-w-md px-4 py-12 text-sm">
              <Progress value={progress?.total ? progress.done * 100 / progress.total : null}>
                <ProgressLabel className="flex items-center gap-2">
                  <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                  {progress ? t(`voiceSplit.progress.${progress.phase}`) : t("voiceSplit.analyzing")}
                </ProgressLabel>
                {!!progress?.total && (
                  <span className="ml-auto tabular-nums text-muted-foreground">
                    {t("voiceSplit.progress.count", { done: progress.done, total: progress.total })}
                  </span>
                )}
              </Progress>
            </div>
          ) : groups.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              {t("voiceSplit.noGroups")}
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {groups.map((group, gIdx) => {
                if (hidden(group, groups) || (onlyOpen && !isOpenForReview(group))) return null;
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
                      disabled={onlyOpen}
                      onClick={() => removeGroup(gIdx)}
                      aria-label={t("voiceSplit.removeGroup")}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                  <div className="grid grid-cols-[minmax(140px,2fr)_1fr_1fr_1fr] gap-2">
                    {ASSIGNMENT_FIELDS.map((field) => {
                      const label = t(`voiceSplit.fields.${field}`);
                      const value = group.assignment[field];
                      if (field === "instrument" || field === "voice") {
                        return <PartAssignmentInput key={field} label={label} value={value}
                          options={field === "instrument" ? instrumentNames : VOICES}
                          onChange={(next) => assignField(gIdx, field, next)} />;
                      }
                      return <Input key={field} aria-label={label} placeholder={label} value={value}
                        onChange={(e) => assignField(gIdx, field, e.target.value)} />;
                    })}
                  </div>
                  {group.assignment.instrument !== group.detectedInstrument &&
                    instrumentNames.includes(group.assignment.instrument) && (
                      <RememberTerm key={group.pages[0]?.page} hint={group.labelHint ?? ""}
                        language={targetLanguage} instrument={group.assignment.instrument} />
                    )}
                  <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
                    {!group.excluded && !group.assignment.instrument.trim() && (
                      <span className="text-destructive">{t("voiceSplit.unconfirmed")}</span>
                    )}
                    {group.kind && group.kind !== "part" && <span>{t(`voiceSplit.kinds.${group.kind}`)}</span>}
                    {!!group.reviewReasons?.length && (
                      <ul className="list-disc pl-5">
                        {group.reviewReasons.map((reason) => <li key={reason}>{t(`voiceSplit.reasons.${reason}`)}</li>)}
                      </ul>
                    )}
                    {group.review && !group.reviewReasons?.length && <span>{t("voiceSplit.needsReview")}</span>}
                    {(group.review || !!group.reviewReasons?.length) && (
                      <Button variant="outline" size="sm"
                        disabled={!group.assignment.instrument.trim()}
                        onClick={() => setGroups((current) => current.map((g, index) =>
                          index === gIdx ? { ...g, reviewed: !g.reviewed } : g
                        ))}
                      >
                        {t(group.reviewed ? "voiceSplit.reopenReview" : "voiceSplit.markReviewed")}
                      </Button>
                    )}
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
                        <Button variant="outline" size="sm" onClick={() => setPreviewPage(p.page)}>
                          <ZoomIn aria-hidden="true" />
                          {t("voiceSplit.enlargePage", { n: p.page + 1 })}
                        </Button>
                        {p.inferred && (
                          <span className="text-center text-xs text-muted-foreground">
                            {t("voiceSplit.inferredPage")}
                          </span>
                        )}
                        <div className="flex gap-0.5">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            disabled={onlyOpen || visibleNeighbour(gIdx, -1) < 0}
                            onClick={() => movePage(gIdx, pIdx, -1)}
                            aria-label={t("voiceSplit.moveLeft")}
                          >
                            <ChevronLeft className="size-3.5" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            disabled={onlyOpen || visibleNeighbour(gIdx, 1) < 0}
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
              {onlyOpen && openGroups === 0 && <p>{t("voiceSplit.noOpen")}</p>}
              <Button variant="outline" onClick={addGroup} className="self-start">
                <Plus className="size-4" /> {t("voiceSplit.addGroup")}
              </Button>
            </div>
          )}
        </div>

        {!validation.ok && !isAnalyzing && groups.length > 0 && (
          <p className="text-xs text-destructive">{validation.message}</p>
        )}

        {previewPage !== null && (
          <VoicePagePreview key={previewPage} project={project} filename={filename} page={previewPage}
            onClose={() => setPreviewPage(null)} />
        )}

        <DialogFooter>
          {saveDraft.isError && (
            <Button variant="destructive" onClick={() => onOpenChange(false)} disabled={isSplitting}>
              {t("voiceSplit.closeUnsaved")}
            </Button>
          )}
          <Button
            variant="outline"
            onClick={closeReview}
            disabled={isSplitting || saveDraft.isPending}
          >
            {t("voiceSplit.cancel")}
          </Button>
          <Button variant="outline" onClick={() => saveReview(false)}
            disabled={!hasChanges || isSplitting || saveDraft.isPending}
          >
            {t("voiceSplit.saveDraft")}
          </Button>
          <Button
            onClick={handleSplit}
            disabled={isAnalyzing || isSplitting || saveDraft.isPending || !validation.ok}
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
