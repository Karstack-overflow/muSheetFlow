import { Suspense, useEffect, useRef } from "react";
import { useIsMutating, useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ChevronDown, Loader2, RefreshCcw } from "lucide-react";
import { toast } from "sonner";
import { api, serverMessage } from "@/lib/api";
import { processingRequest, settingsChanged } from "@/lib/jobs";
import { isJobRunning, projectProcessingQueryOptions } from "@/lib/queries";
import type { FileInfo, ProjectSettings } from "@/lib/types";
import { queryClient } from "@/main";
import JobView from "../jobs/JobView";
import { Button } from "../ui/button";
import ProcessingOptions from "./ProcessingOptions";

/** The last step: finished parts are made by themselves, then checked and packed. */
export default function ZipStep({ project, files, settings, onSettingsChange, onReview }: {
  project: string;
  files: FileInfo[];
  settings: ProjectSettings;
  onSettingsChange: (updates: Partial<ProjectSettings>) => void;
  onReview: (filename: string) => void;
}) {
  const { t } = useTranslation();
  // Other steps may still be sending their last change.
  const preparing = useIsMutating({ mutationKey: ["prepare", project] }) > 0;
  const saving = useIsMutating({ mutationKey: ["job-results"] }) > 0;
  const { data, error, isFetchedAfterMount } = useQuery({
    ...projectProcessingQueryOptions(project),
    enabled: !preparing,
    refetchInterval: ({ state }) => (isJobRunning(state.data?.job ?? undefined) ? 1500 : false),
  });
  const start = useMutation({
    mutationFn: () => api.post(`/projects/${encodeURIComponent(project)}/export`,
      { ...processingRequest(settings), automatic: true }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
    onError: (failure) => toast.error(t("export.error"), { description: serverMessage(failure) }),
  });

  const current = !preparing && isFetchedAfterMount ? data : undefined;
  const job = current?.job;
  const running = isJobRunning(job ?? undefined);
  const outdated = !!current?.outdated_files.length;
  const needed = !!current && !running && job?.status !== "failed" && (!job || outdated);
  // Unfinished reviews would be processed as one large PDF or with the former parts.
  const openReviews = files.filter((file) => file.draft);

  // Once per state of the project: a run that cannot start must not be repeated endlessly.
  const started = useRef<string>(undefined);
  const { mutate: startRun } = start;
  const state = needed && !openReviews.length ? `${job?.id ?? ""}:${current.outdated_files.join("/")}` : undefined;
  useEffect(() => {
    if (state === undefined || started.current === state) return;
    started.current = state;
    startRun();
  }, [state, startRun]);

  if (error) return <p role="alert">{serverMessage(error)}</p>;
  if (!current) return <Loader2 className="mx-auto my-10 animate-spin" />;

  const changedSettings = !!job && !running && settingsChanged(job, settings);
  const again = (
    <Button variant={changedSettings ? "default" : "outline"} disabled={running || saving || start.isPending} onClick={() => startRun()}>
      <RefreshCcw />{t(job ? "zip.processAgain" : "zip.process")}
    </Button>
  );
  return (
    <div className="space-y-4">
      <details className="group rounded-xl border px-4 py-3">
        <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium">
          <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden="true" />
          {t("zip.options")}
          <span className="font-normal text-muted-foreground">{t("zip.optionsHint")}</span>
        </summary>
        <div className="space-y-6 pt-4">
          <ProcessingOptions settings={settings} onChange={onSettingsChange} />
          {!changedSettings && again}
        </div>
      </details>
      {changedSettings && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500 p-3 text-sm">
          <p>{t("zip.settingsChanged")}</p>
          {again}
        </div>
      )}
      {needed && openReviews.length > 0 && (
        <div className="space-y-3 rounded-lg border border-amber-500 p-3 text-sm">
          <p>{t("zip.openReview", { files: openReviews.map((file) => file.filename).join(", ") })}</p>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => onReview(openReviews[0].filename)}>{t("parts.resume")}</Button>
            <Button size="sm" variant="outline" disabled={start.isPending} onClick={() => startRun()}>{t("zip.processAnyway")}</Button>
          </div>
        </div>
      )}
      {job?.status === "failed" && again}
      {job && !(needed && !openReviews.length)
        ? <Suspense fallback={<Loader2 className="mx-auto my-10 animate-spin" />}><JobView key={job.id} jobId={job.id} embedded /></Suspense>
        : needed && !openReviews.length && (start.isError ? again : <Loader2 className="mx-auto my-10 animate-spin" />)}
    </div>
  );
}
