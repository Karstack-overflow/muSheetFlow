import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useSuspenseQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { AlertCircleIcon, CircleCheck, Download, FileSpreadsheet, Loader2, Save } from "lucide-react";
import { toast } from "sonner";

import { LoadingActivity } from "@/components/LoadingActivity";
import { ReviewSummary, SuccessBadge, WarningBadge } from "@/components/StatusBadges";
import CheckedPart from "@/components/jobs/CheckedPart";
import PartCard from "@/components/jobs/PartCard";
import { API_BASE_URL } from "@/lib/api";
import PagePreview from "@/components/PagePreview";
import ScoreExportDialog from "@/components/jobs/ScoreExportDialog";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Progress, ProgressLabel } from "@/components/ui/progress";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { PART_ASSIGNMENT_FIELDS, partAssignmentOptions } from "@/lib/constants";
import { downloadFile } from "@/lib/download";
import { zipUrl } from "@/lib/jobs";
import { partListCsv } from "@/lib/partList";
import {
  isJobRunning, jobDetailsQueryOptions, jobLanguageMutationOptions, jobResultsMutationOptions,
  jobResultsQueryOptions, mappingsQueryOptions, partOptionsQueryOptions, piecesQueryOptions, voiceFilePath,
} from "@/lib/queries";
import type { Job, JobResult } from "@/lib/types";
import { needsReview } from "@/lib/voiceReview";
import { queryClient } from "@/main";

/** A job while it runs, or its finished parts. Within its project the title and language are already on the page. */
export default function JobView({ jobId, embedded = false }: { jobId: string; embedded?: boolean }) {
  const { t } = useTranslation();
  const { data: job } = useSuspenseQuery({
    ...jobDetailsQueryOptions(jobId),
    refetchInterval: ({ state }) => (isJobRunning(state.data) ? 1500 : false),
  });

  if (isJobRunning(job)) return <JobProgress job={job} embedded={embedded} />;
  if (job.status === "failed") {
    return (
      <Alert variant="destructive">
        <AlertCircleIcon />
        <AlertTitle>{t("jobDetail.failed", { project: job.project })}</AlertTitle>
        <AlertDescription>{job.error}</AlertDescription>
      </Alert>
    );
  }
  if (job.workflow === "pieces") return <PiecesResult job={job} embedded={embedded} />;
  return <JobEditor job={job} embedded={embedded} />;
}

/** The ZIP of a project with one part and many pieces. Its details are edited in the project. */
function PiecesResult({ job, embedded }: { job: Job; embedded: boolean }) {
  const { t, i18n } = useTranslation();
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  const [compared, setCompared] = useState<string>();
  const { data } = useQuery({ ...piecesQueryOptions(job.project), enabled: embedded && !!job.stained?.length });
  const pages = data?.pieces.find(({ filename }) => filename === compared)?.page_count ?? 1;
  return (
    <div className="space-y-4">
      {!embedded && <h1 className="text-2xl font-semibold">{job.project}</h1>}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-card p-4">
        <CircleCheck className="size-5 text-green-700 dark:text-green-400" aria-hidden="true" />
        <div className="grow">
          <p className="font-medium">{t("pieces.zipReady", { count: job.total })}</p>
          {job.created_at && <p className="text-sm text-muted-foreground">{date.format(new Date(job.created_at))}</p>}
        </div>
        <Button nativeButton={false} render={<a href={zipUrl(job)} download />}><Download />{t("pieces.download")}</Button>
      </div>
      {embedded && !!job.stained?.length && (
        <div className="space-y-2 rounded-lg border border-amber-500 p-3 text-sm">
          <p>{t("pieces.stained")}</p>
          <div className="flex flex-wrap gap-1">
            {job.stained.map((filename) => (
              <Button key={filename} variant="outline" size="sm" className="h-auto whitespace-normal" onClick={() => setCompared(filename)}>
                {filename}
              </Button>
            ))}
          </div>
        </div>
      )}
      {compared && (
        <PagePreview title={compared} description={t("pieces.beforeAfter")} onClose={() => setCompared(undefined)}
          urls={Array.from({ length: pages * 2 }, (_, index) =>
            `${API_BASE_URL}${voiceFilePath(job.project, compared)}/voice-preview/${Math.floor(index / 2)}?region=page&cleaned=${index % 2 === 1}`)} />
      )}
    </div>
  );
}

function JobProgress({ job, embedded }: { job: Job; embedded: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="mx-auto max-w-md space-y-4 py-16">
      {!embedded && <h1 className="text-2xl font-semibold">{job.project}</h1>}
      <Progress value={job.total ? job.progress * 100 / job.total : null}>
        <ProgressLabel className="flex items-center gap-2">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          {t("jobDetail.processing")}
        </ProgressLabel>
        {!!job.total && (
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {t("voiceSplit.progress.count", { done: job.progress, total: job.total })}
          </span>
        )}
      </Progress>
      <p className="text-sm text-muted-foreground">{t("jobDetail.processingHint")}</p>
    </div>
  );
}

function JobEditor({ job, embedded }: { job: Job; embedded: boolean }) {
  const { t } = useTranslation();
  const { data: jobResults } = useSuspenseQuery(jobResultsQueryOptions(job.id));
  const { data: mappings } = useSuspenseQuery(mappingsQueryOptions());
  const { data: partOptions } = useSuspenseQuery(partOptionsQueryOptions());

  const [enlarged, setEnlarged] = useState<JobResult | null>(null);
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set());
  const [edits, setEdits] = useState<JobResult[] | null>(null);
  const results = edits ?? jobResults;

  // Corrections are saved by themselves, the last ones when the view closes.
  const { mutate: save, isPending: saving, isError: notSaved } = useMutation({
    ...jobResultsMutationOptions(),
    mutationKey: ["job-results"],
    scope: { id: `job-results-${job.id}` },
  });
  const unsaved = useRef<JobResult[]>(undefined);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const flush = useCallback(() => {
    clearTimeout(timer.current);
    const next = unsaved.current;
    unsaved.current = undefined;
    if (next) {
      save({ jobId: job.id, results: next }, { onSuccess: () => setEdits((now) => (now === next ? null : now)) });
    }
  }, [job.id, save]);
  useEffect(() => flush, [flush]);
  useEffect(() => {
    if (!edits) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [edits]);

  const openCount = results.filter(needsReview).length;
  const duplicates = results.filter((part) => part.duplicate_of).length;
  const pages = results.reduce((total, part) => total + (part.page_count ?? 0), 0);
  const saveLanguage = useMutation(jobLanguageMutationOptions());

  const hasZip = job.status === "completed" && !!job.result_file && !job.zip_outdated && !edits;

  const instruments = [...new Set(mappings.map((entry) => entry[job.target_language]).filter(Boolean))].sort();
  const options = partAssignmentOptions(instruments, partOptions, job.target_language);

  const updatePart = (index: number, changes: Partial<JobResult>) => {
    const next = results.map((part, i) => (i === index ? { ...part, ...changes } : part));
    setEdits(next);
    unsaved.current = next;
    clearTimeout(timer.current);
    // Typing pauses are short; a decision such as "checked" is kept at once.
    timer.current = setTimeout(flush, changes.reviewed || "excluded" in changes ? 0 : 700);
  };

  const toggle = (file: string) => setExpanded((prev) => {
    const next = new Set(prev);
    if (!next.delete(file)) next.add(file);
    return next;
  });

  // A checked part being corrected stays where it was opened, so its card does not jump away while typing.
  const entries = results.map((part, index) => ({ part, index }));
  const isOpen = ({ part }: { part: JobResult }) => needsReview(part) && !expanded.has(part.temp_file);
  const open = entries.filter(isOpen);
  const checked = entries.filter((entry) => !isOpen(entry));

  const card = (part: JobResult, index: number) => (
    <PartCard jobId={job.id} part={part} options={options} language={job.target_language}
      onChange={(changes) => updatePart(index, changes)}
      onReviewed={(reviewed) => {
        updatePart(index, { reviewed });
        if (expanded.has(part.temp_file)) toggle(part.temp_file);
      }}
      onPreview={() => setEnlarged(part)} />
  );

  const downloadPartList = () => {
    const header = [
      ...PART_ASSIGNMENT_FIELDS.map((field) => t(`voiceSplit.fields.${field}`)),
      t("partList.pages"), t("partList.included"), t("partList.file"),
    ];
    downloadFile(`${job.project} - ${t("partList.name")}.csv`,
      new Blob([partListCsv(results, header, t("partList.yes"), t("partList.no"))], { type: "text/csv;charset=utf-8" }));
  };

  return (
    <div className="flex flex-col gap-4">
      <LoadingActivity showLoader={saveLanguage.isPending} />
      {!embedded && (
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold">{job.project}</h1>
            <p className="text-sm text-muted-foreground">{t("jobDetail.assignHint")}</p>
          </div>
          <Label className="font-normal" title={t("jobDetail.outputLanguageDesc")}>
            {t("export.ocrLanguage")}
            <Select disabled={!!edits} value={job.target_language}
              items={{ Deutsch: t("export.german"), English: t("export.english") }}
              onValueChange={(newLang) => newLang &&
                saveLanguage.mutate({ newLang, jobId: job.id }, { onSuccess: () => setEdits(null) })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="Deutsch">{t("export.german")}</SelectItem>
                <SelectItem value="English">{t("export.english")}</SelectItem>
              </SelectContent>
            </Select>
          </Label>
        </div>
      )}

      <div className="-mx-3 flex flex-wrap items-center gap-x-4 gap-y-2 border-b bg-background px-3 py-3 sm:-mx-4 sm:px-4 md:sticky md:top-14 md:z-10">
        <ReviewSummary pages={pages} parts={results.length} copies={duplicates} />
        {openCount > 0
          ? <WarningBadge>{t("voiceSplit.openCount", { count: openCount })}</WarningBadge>
          : <SuccessBadge>{t("voiceSplit.noOpen")}</SuccessBadge>}
        <div className="flex flex-wrap items-center gap-2 lg:ml-auto">
          <Button variant="ghost" onClick={downloadPartList} title={t("partList.description")}>
            <FileSpreadsheet />
            {t("partList.name")}
          </Button>
          {edits && notSaved && !saving ? (
            <Button variant="destructive" onClick={() => { unsaved.current = results; flush(); }}>
              <Save />
              {t("jobDetail.save")}
            </Button>
          ) : (
            <span role="status" className="text-sm text-muted-foreground">{t(edits ? "jobDetail.saving" : "jobDetail.saved")}</span>
          )}
          <ScoreExportDialog
            jobId={job.id}
            project={job.project}
            openCount={openCount}
            results={results}
            hasZip={hasZip}
            onInclude={(index, include) => updatePart(index, { excluded: !include })}
            onComplete={(saved) => {
              clearTimeout(timer.current);
              unsaved.current = undefined;
              queryClient.setQueryData(["jobs", job.id, "results"], saved);
              setEdits(null);
              queryClient.invalidateQueries({ queryKey: ["jobs"], refetchType: "all" });
              toast.success(t("jobDetail.finalized"));
            }}
          />
          {hasZip && (
            <Button nativeButton={false}
              render={<a href={zipUrl(job)} download />}>
              <Download />
              {t("jobDetail.downloadZip")}
            </Button>
          )}
        </div>
      </div>

      {job.zip_outdated && (
        <p role="status" className="text-sm text-amber-800 dark:text-amber-300">{t("jobDetail.changedZip")}</p>
      )}
      {results.length > 0 && !openCount && !hasZip && (
        <p role="status" className="flex items-center gap-2 rounded-xl bg-green-600/10 p-4 font-medium text-green-800 dark:text-green-300">
          <CircleCheck className="size-5 shrink-0" aria-hidden="true" />
          {t("jobDetail.allChecked")}
        </p>
      )}
      {open.length > 0 && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3 3xl:grid-cols-4">
          {open.map(({ part, index }) => <Fragment key={part.temp_file}>{card(part, index)}</Fragment>)}
        </div>
      )}
      {checked.length > 0 && (
        <section className="space-y-2">
          <div>
            <h2 className="text-lg font-semibold">{t("review.checkedParts", { count: checked.length })}</h2>
            <p className="text-sm text-muted-foreground">{t("review.checkedHint")}</p>
          </div>
          <ul className="divide-y rounded-xl border">
            {checked.map(({ part, index }) => (
              <CheckedPart key={part.temp_file} part={part} expanded={expanded.has(part.temp_file)}
                onToggle={() => toggle(part.temp_file)}
                onInclude={(include) => updatePart(index, { excluded: !include })}
                onPreview={() => setEnlarged(part)}>
                {card(part, index)}
              </CheckedPart>
            ))}
          </ul>
        </section>
      )}

      {enlarged && (
        <PagePreview title={enlarged.original_filename} onClose={() => setEnlarged(null)}
          description={enlarged.raw_ocr && t("jobDetail.ocrText", { text: enlarged.raw_ocr })}
          urls={Array.from({ length: enlarged.page_count ?? 1 }, (_, page) =>
            `${API_BASE_URL}/jobs/${job.id}/files/${encodeURIComponent(enlarged.temp_file)}/pages/${page}`)} />
      )}
    </div>
  );
}
