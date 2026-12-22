import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Copy, Loader2, Scissors } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog";
import VoiceGroupCard from "./VoiceGroupCard";
import VoicePagePreview from "./VoicePagePreview";
import { PART_ASSIGNMENT_FIELDS, partAssignmentOptions } from "@/lib/constants";
import { SuccessBadge, WarningBadge } from "../StatusBadges";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Label } from "../ui/label";
import { Progress, ProgressLabel } from "../ui/progress";
import { analyzeVoicesMutationOptions, mappingsQueryOptions, partOptionsQueryOptions, splitVoicesMutationOptions, voiceAnalysisProgressOptions } from "@/lib/queries";
import { queryClient } from "@/main";
import { api } from "@/lib/api";
import {
  assignmentName, copyTargets, isFurtherCopy, isOpenForReview, joinAsCopy, pageRange, removeVoiceGroup, splitVoiceGroup,
  toReviewGroups, type ReviewGroup,
} from "@/lib/voiceReview";
import type { VoiceAssignment, VoiceReviewDraft } from "@/lib/types";

export default function SplitByVoicesDialog({
  project,
  filename,
  targetLanguage,
  revision,
  open,
  onOpenChange,
}: {
  project: string;
  filename: string;
  targetLanguage: string;
  revision?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { t } = useTranslation();
  const [groups, setGroups] = useState<ReviewGroup[]>([]);
  const [pageCount, setPageCount] = useState<number>(0);
  const [sourceRevision, setSourceRevision] = useState("");
  const [previewPage, setPreviewPage] = useState<ReviewGroup["pages"][number] | null>(null);
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [saved, setSaved] = useState<{ groups: ReviewGroup[]; separateSets: Set<number> } | null>(null);
  // Copy sets shown as one card per copy; all others show only their first copy.
  const [separateSets, setSeparateSets] = useState<Set<number>>(new Set());

  // A further copy hides behind the card of its first copy while that card exists.
  const hidden = (g: ReviewGroup, all: ReviewGroup[]) =>
    isFurtherCopy(g) && g.copySet !== undefined && !separateSets.has(g.copySet)
    && all.some((h) => h.copySet === g.copySet && h.copy?.number === 1);
  // The group and the hidden copies behind its card, which follow its name and fields.
  const withHiddenCopies = (groupIdx: number, all: ReviewGroup[]) => {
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
  const partOptions = useQuery({ ...partOptionsQueryOptions(), enabled: open });
  const instrumentNames = useMemo(
    () => Array.from(new Set((mappings.data ?? []).map((m) => (m as Record<string, string>)[targetLanguage] || m.English).filter(Boolean))).sort(),
    [mappings.data, targetLanguage],
  );
  const assignmentOptions = partAssignmentOptions(
    instrumentNames, partOptions.data ?? { keys: [], clefs: [] }, targetLanguage);

  useEffect(() => {
    if (!open) return;
    let current = true;
    // getRandomValues also works on HTTP when the app is opened on the local network.
    const progressId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (byte) => byte.toString(16).padStart(2, "0")).join("");
    analyzeMutation.mutate(
      { projectName: project, filename, targetLanguage, progressId, revision },
      {
        onSuccess: (data) => {
          if (!current) return;
          const draft = "draft" in data ? data.draft : null;
          const nextGroups = "draft" in data ? data.draft.groups : toReviewGroups(data.groups);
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
  }, [open, project, filename, targetLanguage, revision]);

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

  const updateGroup = (groupIdx: number, changes: Partial<ReviewGroup>) =>
    setGroups((prev) => prev.map((g, i) => (i === groupIdx ? { ...g, ...changes } : g)));

  const removeGroup = (groupIdx: number) => {
    const next = removeVoiceGroup(groups, groupIdx, hidden);
    if (!next) {
      toast.info(t("voiceSplit.noMergeTarget"));
      return;
    }
    setGroups(next);
    const [page] = groups[groupIdx].pages;
    const target = page && next.find((group) => group.pages.includes(page));
    if (target) {
      toast.info(t("voiceSplit.merged", { range: pageRange(groups[groupIdx]), name: target.name }), {
        // Undo only while nothing else changed.
        action: { label: t("voiceSplit.undo"), onClick: () => setGroups((now) => (now === next ? groups : now)) },
      });
    }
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
          PART_ASSIGNMENT_FIELDS.map((field) => [field, g.assignment[field].trim()]),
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
      <DialogContent className="flex max-h-[94vh] flex-col overflow-hidden sm:max-w-6xl">
        <DialogHeader>
          <DialogTitle className="pr-8 leading-snug">{t("voiceSplit.title", { filename })}</DialogTitle>
          <DialogDescription>{t("voiceSplit.description")}</DialogDescription>
        </DialogHeader>

        {groups.length > 0 && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            <span>{t("review.summary", { pages: pageCount, parts, duplicates })}</span>
            {openGroups > 0
              ? <WarningBadge>{t("voiceSplit.openCount", { count: openGroups })}</WarningBadge>
              : <SuccessBadge>{t("voiceSplit.noOpen")}</SuccessBadge>}
            <Label className="ml-auto font-normal">
              <Checkbox checked={onlyOpen} onCheckedChange={(checked) => setOnlyOpen(checked === true)} />
              {t("voiceSplit.onlyOpen")}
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
                const firstCopy = group.copy?.number === 1;
                return (
                  <VoiceGroupCard key={gIdx} group={group} options={assignmentOptions} targetLanguage={targetLanguage}
                    locked={onlyOpen}
                    canMoveBack={visibleNeighbour(gIdx, -1) >= 0} canMoveOn={visibleNeighbour(gIdx, 1) >= 0}
                    onRename={(name) => renameGroup(gIdx, name)}
                    onAssign={(field, value) => assignField(gIdx, field, value)}
                    onUpdate={(changes) => updateGroup(gIdx, changes)}
                    onRemove={() => removeGroup(gIdx)}
                    onPreview={setPreviewPage}
                    onMovePage={(pageIdx, direction) => movePage(gIdx, pageIdx, direction)}
                    // A split would leave the copies behind this card as they are.
                    onSplit={collapsedCopies.length ? undefined
                      : (pageIdx) => setGroups(splitVoiceGroup(groups, gIdx, pageIdx))}
                    joinActions={copyTargets(groups, gIdx).map((target) => (
                      <Button key={target} variant="outline" size="sm"
                        onClick={() => setGroups(joinAsCopy(groups, gIdx, target))}>
                        <Copy /> {t("voiceSplit.joinAsCopy", { range: pageRange(groups[target]) })}
                      </Button>
                    ))}
                    copyActions={group.copy && (
                      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                        <Copy className="size-4" aria-hidden="true" />
                        {collapsedCopies.length > 0
                          ? `${t("voiceSplit.copies", { count: collapsedCopies.length + 1 })} · ${
                            t("voiceSplit.furtherCopyPages", { pages: collapsedCopies.map(pageRange).join(", ") })}`
                          : t("voiceSplit.copy", { number: group.copy.number, count: group.copy.count })}
                        {firstCopy && (
                          <Button variant="outline" size="sm" onClick={() => toggleSeparate(group.copySet)}>
                            {collapsedCopies.length > 0 ? t("voiceSplit.showCopies") : t("voiceSplit.joinCopies")}
                          </Button>
                        )}
                        {firstCopy && (
                          <Button variant="outline" size="sm" onClick={() => toggleCopies(group.copySet)}>
                            {groups.some((g) => g.copySet === group.copySet && g.excluded)
                              ? t("voiceSplit.exportAllCopies")
                              : t("voiceSplit.exportOneCopy")}
                          </Button>
                        )}
                      </div>
                    )} />
                );
              })}
              {onlyOpen && openGroups === 0 && <p>{t("voiceSplit.noOpen")}</p>}
            </div>
          )}
        </div>

        {!validation.ok && !isAnalyzing && groups.length > 0 && (
          <p className="text-xs text-destructive">{validation.message}</p>
        )}

        {previewPage !== null && (
          <VoicePagePreview key={previewPage.page} project={project} filename={filename}
            page={previewPage.page} turn={previewPage.turn ?? 0} revision={sourceRevision}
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
          {!isAnalyzing && <>
            <Button variant="outline" onClick={() => saveReview(false)}
              disabled={!hasChanges || isSplitting || saveDraft.isPending}
            >
              {t("voiceSplit.saveDraft")}
            </Button>
            <Button
              onClick={handleSplit}
              disabled={isSplitting || saveDraft.isPending || !validation.ok}
            >
              {isSplitting ? (
                <>
                  <Loader2 className="size-4 animate-spin" /> {t("voiceSplit.splitting")}
                </>
              ) : (
                <><Scissors /> {t("voiceSplit.split", { count: parts })}</>
              )}
            </Button>
          </>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
