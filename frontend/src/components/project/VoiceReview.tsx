import { useEffect, useMemo, useRef, useState } from "react";
import { useIsMutating, useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ArrowDown, ArrowLeft, Copy, Loader2, Scissors } from "lucide-react";

import VoiceGroupCard from "./VoiceGroupCard";
import { useAssignmentOptions } from "./useAssignmentOptions";
import { PART_ASSIGNMENT_FIELDS } from "@/lib/constants";
import PagePreview from "../PagePreview";
import { ReviewSummary, SuccessBadge, WarningBadge } from "../StatusBadges";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "../ui/dialog";
import { Label } from "../ui/label";
import { Progress, ProgressLabel } from "../ui/progress";
import {
  forgetVoiceAnalyses, splitVoicesMutationOptions, voiceAnalysisIdOptions, voiceAnalysisProgressOptions,
  voiceAnalysisQueryOptions, voiceFilePath,
} from "@/lib/queries";
import { queryClient } from "@/main";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import {
  assignmentName, copyTargets, groupsForSplit, hasInstrument, isExported, isFurtherCopy, isHiddenCopy, isOpenForReview,
  joinAsCopy, keptPages, pageRange, removeVoiceGroup,
  splitVoiceGroup, toggleSkipped, toReviewGroups, type ReviewGroup,
} from "@/lib/voiceReview";
import type { VoiceAnalysis, VoiceAssignment, VoiceReviewDraft } from "@/lib/types";

type ReviewProps = {
  project: string;
  filename: string;
  targetLanguage: string;
  onClose: () => void;
};

/** Changes are saved as a draft by themselves, also when the page is left. */
function Review({ project, filename, targetLanguage, onClose, analysis }: ReviewProps & {
  analysis: VoiceAnalysis | { draft: VoiceReviewDraft };
}) {
  const { t } = useTranslation();
  const [initial] = useState(() => "draft" in analysis
    ? { groups: analysis.draft.groups as ReviewGroup[], separateSets: new Set(analysis.draft.separate_sets) }
    : { groups: toReviewGroups(analysis.groups), separateSets: new Set<number>() });
  const { page_count: pageCount, source_revision: sourceRevision } = "draft" in analysis ? analysis.draft : analysis;
  const [groups, setGroups] = useState(initial.groups);
  const [preview, setPreview] = useState<{ group: ReviewGroup; start: number } | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const [saved, setSaved] = useState(initial);
  // Copy sets explicitly expanded by the reviewer.
  const [separateSets, setSeparateSets] = useState(initial.separateSets);

  const hidden = (g: ReviewGroup, all: ReviewGroup[]) => isHiddenCopy(g, all, separateSets);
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

  const finished = useRef(false);
  const close = () => {
    finished.current = true;
    onClose();
  };
  // The analysis stays in use until this review closes: forgetting it earlier would reload the view.
  const left = useRef(false);
  const outdated = useRef(false);
  const forgetAnalysis = () => {
    outdated.current = true;
    if (left.current) forgetVoiceAnalyses(project, filename);
  };
  useEffect(() => {
    left.current = false;
    return () => {
      left.current = true;
      if (outdated.current) forgetVoiceAnalyses(project, filename);
    };
  }, [project, filename]);
  const analysisKey = voiceAnalysisQueryOptions(project, filename, targetLanguage).queryKey;
  const { mutate: split, isPending: isSplitting } = useMutation({
    ...splitVoicesMutationOptions(),
    onSuccess: (data) => {
      forgetAnalysis();
      queryClient.invalidateQueries({ queryKey: ["project-files", project] });
      toast.success(t("voiceSplit.success", { count: data.created_files.length }));
      close();
    },
  });
  const saveDraft = useMutation({
    scope: { id: `voice-draft-${project}-${filename}` },
    mutationFn: ({ draft }: { draft: VoiceReviewDraft; close: boolean; sets: Set<number> }) =>
      api.put(voiceFilePath(project, filename) + "/voice-draft", draft),
    onSuccess: (_, { draft, close: closing, sets }) => {
      setSaved({ groups: draft.groups, separateSets: sets });
      queryClient.setQueryData(analysisKey, { draft });
      queryClient.invalidateQueries({ queryKey: ["project-files", project] });
      if (closing) close();
    },
    onError: () => {
      forgetAnalysis();
      toast.error(t("voiceSplit.draftError"));
    },
  });

  const saveReview = (closing: boolean) =>
    saveDraft.mutate({
      close: closing,
      sets: separateSets,
      draft: { source_revision: sourceRevision, page_count: pageCount, separate_sets: [...separateSets], groups },
    });

  const hasChanges = groups !== saved.groups || separateSets !== saved.separateSets;
  const latestSave = useRef(() => {});
  useEffect(() => {
    latestSave.current = () => {
      if (hasChanges && !finished.current && !isSplitting) saveReview(false);
    };
  });
  useEffect(() => () => latestSave.current(), []);
  const canAutosave = hasChanges && !isSplitting && !saveDraft.isPending && !saveDraft.isError;
  useEffect(() => {
    if (!canAutosave) return;
    const timer = setTimeout(() => latestSave.current(), 2000);
    return () => clearTimeout(timer);
  }, [canAutosave, groups, separateSets]);
  useEffect(() => {
    if (!hasChanges) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasChanges]);
  const closeReview = () => {
    if (hasChanges) saveReview(true);
    else close();
  };
  const assignmentOptions = useAssignmentOptions(targetLanguage);

  /** Scroll to the next open part below, or to the first one again. */
  const showNextOpen = () => {
    const open = [...list.current?.querySelectorAll("[data-open]") ?? []];
    const next = open.find((card) => card.getBoundingClientRect().top > 100) ?? open[0];
    next?.scrollIntoView({ block: "start", behavior: "smooth" });
  };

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
    if (!nonEmpty.some(isExported)) return { ok: false, message: t("voiceSplit.validationEmpty") };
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

  const handleSplit = (acceptOpen = false) => {
    const selected = groupsForSplit(groups, acceptOpen);
    if (!selected) {
      setConfirming(true);
      return;
    }
    setConfirming(false);
    const payload = selected.map((g) => ({
      name: g.name.trim() || "Voice",
      pages: keptPages(g).map((p) => p.page),
      assignment: hasInstrument(g.assignment) ? Object.fromEntries(
        PART_ASSIGNMENT_FIELDS.map((field) => [field, g.assignment[field].trim()]),
      ) as VoiceAssignment : undefined,
    }));
    split({ projectName: project, filename, groups: payload, sourceRevision });
  };

  const duplicates = groups.filter(isFurtherCopy).length;
  const parts = groups.filter(isExported).length;
  const openGroups = groups.filter(isOpenForReview);
  const splitDisabled = isSplitting || saveDraft.isPending || !validation.ok;

  return (
    <div className="space-y-3">
        {groups.length > 0 && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            <ReviewSummary pages={pageCount} parts={parts} copies={duplicates} />
            {openGroups.length > 0
              ? <WarningBadge>{t("voiceSplit.openCount", { count: openGroups.length })}</WarningBadge>
              : <SuccessBadge>{t("voiceSplit.noOpen")}</SuccessBadge>}
            <Label className="ml-auto font-normal">
              <Checkbox checked={showAll} onCheckedChange={(checked) => setShowAll(checked === true)} />
              {t("voiceSplit.showAll")}
            </Label>
          </div>
        )}
          {groups.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              {t("voiceSplit.noGroups")}
            </p>
          ) : (
            <div ref={list} className="flex flex-col gap-2">
              {groups.map((group, gIdx) => {
                if (hidden(group, groups)) return null;
                const collapsedCopies = group.copy?.number === 1 && group.copySet !== undefined
                  && !separateSets.has(group.copySet)
                  ? groups.filter((g) => g.copySet === group.copySet && hidden(g, groups))
                  : [];
                const firstCopy = group.copy?.number === 1;
                return (
                  <VoiceGroupCard key={group.pages[0]?.page ?? `empty-${gIdx}`} group={group} options={assignmentOptions} targetLanguage={targetLanguage}
                    showAll={showAll}
                    canMoveBack={visibleNeighbour(gIdx, -1) >= 0} canMoveOn={visibleNeighbour(gIdx, 1) >= 0}
                    onRename={(name) => renameGroup(gIdx, name)}
                    onAssign={(field, value) => assignField(gIdx, field, value)}
                    onUpdate={(changes) => updateGroup(gIdx, changes)}
                    onRemove={() => removeGroup(gIdx)}
                    onPreview={(start) => setPreview({ group, start })}
                    onMovePage={(pageIdx, direction) => movePage(gIdx, pageIdx, direction)}
                    onSkipPage={(pageIdx) =>
                      setGroups((prev) => toggleSkipped(prev, gIdx, pageIdx, withHiddenCopies(gIdx, prev)))}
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
                        {firstCopy && group.copySet !== undefined && (collapsedCopies.length > 0 || separateSets.has(group.copySet)) && (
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
            </div>
          )}

        {!validation.ok && groups.length > 0 && (
          <p className="text-xs text-destructive">{validation.message}</p>
        )}

        {preview && (
          <PagePreview title={preview.group.name || filename} start={preview.start} onClose={() => setPreview(null)}
            description={t("voiceSplit.pages", { count: preview.group.pages.length, range: pageRange(preview.group) })}
            urls={preview.group.pages.map(({ page, turn }) => `${API_BASE_URL}${voiceFilePath(project, filename)}/voice-preview/${page}?region=page&revision=${sourceRevision}&turn=${turn ?? 0}`)} />
        )}

        <Dialog open={confirming} onOpenChange={setConfirming}>
          <DialogContent className="max-h-[90vh] grid-rows-[auto_minmax(0,1fr)_auto] sm:max-w-lg">
            <DialogHeader>
              <DialogTitle>{t("voiceSplit.confirmOpen", { count: openGroups.length })}</DialogTitle>
              <DialogDescription>{t("voiceSplit.confirmHint")}</DialogDescription>
            </DialogHeader>
            <ul className="space-y-1 overflow-y-auto">
              {openGroups.map((group) => {
                const pages = keptPages(group).map(({ page }) => page + 1);
                const { assignment } = group;
                return (
                  <li key={pages[0]} className="wrap-anywhere">
                    {t("voiceSplit.pages", { count: pages.length, range: pages.join(", ") })} · {hasInstrument(assignment)
                      ? [assignmentName(assignment), assignment.clef].filter(Boolean).join(" · ")
                      : t("voiceSplit.noInstrument")}
                  </li>
                );
              })}
            </ul>
            <DialogFooter>
              <Button variant="outline" onClick={() => setConfirming(false)}>{t("voiceSplit.backToReview")}</Button>
              <Button onClick={() => handleSplit(true)} disabled={splitDisabled}>{t("voiceSplit.acceptAndCreate")}</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <div className="sticky bottom-0 z-10 flex flex-wrap items-center justify-end gap-2 border-t bg-background py-3">
          <p className="mr-auto text-sm text-muted-foreground" role="status">
            {t(saveDraft.isError ? "voiceSplit.notSaved" : hasChanges ? "voiceSplit.saving" : "voiceSplit.autosaved")}
          </p>
          {saveDraft.isError && <>
            <Button variant="destructive" onClick={close} disabled={isSplitting}>{t("voiceSplit.closeUnsaved")}</Button>
            <Button variant="outline" onClick={() => saveReview(false)} disabled={isSplitting}>{t("voiceSplit.saveDraft")}</Button>
          </>}
          <Button variant="outline" onClick={closeReview} disabled={isSplitting || saveDraft.isPending}>
            <ArrowLeft /> {t("voiceSplit.cancel")}
          </Button>
          {openGroups.length > 0 && (
            <Button onClick={showNextOpen}><ArrowDown /> {t("voiceSplit.nextOpen")}</Button>
          )}
          <Button variant={openGroups.length > 0 ? "outline" : "default"} onClick={() => handleSplit()} disabled={splitDisabled}>
            {isSplitting
              ? <><Loader2 className="animate-spin" /> {t("voiceSplit.splitting")}</>
              : <><Scissors /> {t("voiceSplit.split", { count: parts })}</>}
          </Button>
        </div>
    </div>
  );
}

function AnalysisProgress({ project, filename, targetLanguage }: Omit<ReviewProps, "onClose">) {
  const { t } = useTranslation();
  const { data: id = "" } = useQuery(voiceAnalysisIdOptions(project, filename, targetLanguage));
  const { data: progress } = useQuery({ ...voiceAnalysisProgressOptions(project, filename, id), enabled: !!id });
  return (
    <div className="mx-auto max-w-md space-y-3 px-4 py-12 text-sm">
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
      <p className="text-muted-foreground">{t("voiceSplit.keepsRunning")}</p>
    </div>
  );
}

/** Split one PDF by voices: recognize the parts, then check them. */
export default function VoiceReview(props: ReviewProps) {
  const { t } = useTranslation();
  const { project, filename, targetLanguage, onClose } = props;
  // The preparation step may still be sending its last change.
  const preparing = useIsMutating({ mutationKey: ["prepare", project] }) > 0;
  const { data, error, refetch, isFetching } = useQuery({
    ...voiceAnalysisQueryOptions(project, filename, targetLanguage), enabled: !preparing,
  });
  return (
    <div className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold wrap-anywhere">{t("voiceSplit.title", { filename })}</h2>
        <p className="text-sm text-muted-foreground">{t("voiceSplit.description")}</p>
      </div>
      {data && !preparing ? <Review {...props} analysis={data} /> : (
        <>
          {error && !isFetching
            ? <p role="alert">{serverMessage(error)}</p>
            : <AnalysisProgress project={project} filename={filename} targetLanguage={targetLanguage} />}
          <div className="flex justify-center gap-2">
            <Button variant="outline" onClick={onClose}><ArrowLeft /> {t("voiceSplit.cancel")}</Button>
            {error && !isFetching && <Button onClick={() => refetch()}>{t("voiceSplit.retry")}</Button>}
          </div>
        </>
      )}
    </div>
  );
}
