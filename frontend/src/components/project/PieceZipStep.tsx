import { Suspense } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { FileArchive, Loader2 } from "lucide-react";
import { toast } from "sonner";
import ExportTree from "../ExportTree";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { processingRequest, zipOutdated } from "@/lib/jobs";
import { isUncertain } from "@/lib/pieces";
import { isJobRunning, piecesQueryOptions, projectProcessingQueryOptions, voiceFilePath } from "@/lib/queries";
import type { ProjectSettings } from "@/lib/types";
import { queryClient } from "@/main";
import JobView from "../jobs/JobView";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import ProcessingOptions from "./ProcessingOptions";

/** The last step: one ZIP with a PDF per piece. */
export default function PieceZipStep({ project, settings, onSettingsChange, onReview }: {
  project: string;
  settings: ProjectSettings;
  onSettingsChange: (updates: Partial<ProjectSettings>) => void;
  onReview: () => void;
}) {
  const { t } = useTranslation();
  const path = `/projects/${encodeURIComponent(project)}`;
  const { data, error, isFetchedAfterMount } = useQuery({
    ...piecesQueryOptions(project),
    refetchInterval: ({ state }) => (state.data?.running ? 1500 : false),
  });
  const { data: processing } = useQuery({
    ...projectProcessingQueryOptions(project),
    refetchInterval: ({ state }) => (isJobRunning(state.data?.job ?? undefined) ? 1500 : false),
  });
  const start = useMutation({
    mutationFn: async () => {
      // The last change may not be saved yet.
      await api.put(`${path}/settings`, settings);
      return api.post(`${path}/pieces/export`, { ...processingRequest(settings), process_pages: !!settings.process_pages, combined_pdf: !!settings.combined_pdf });
    },
    onSuccess: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ["jobs"] }), queryClient.invalidateQueries({ queryKey: ["pieces", project] }),
    ]),
    onError: (failure) => toast.error(t("export.error"), { description: serverMessage(failure) }),
  });

  if (error) return <p role="alert">{serverMessage(error)}</p>;
  if (!data || !processing || !isFetchedAfterMount) return <Loader2 className="mx-auto my-10 animate-spin" />;

  const { pieces } = data;
  const { job } = processing;
  const running = isJobRunning(job ?? undefined);
  const waiting = pieces.filter((piece) => !piece.recognized).length;
  const uncertain = pieces.filter(isUncertain).length;
  const untitled = pieces.filter((piece) => piece.recognized && !piece.title.value && !(piece.number && piece.title.status === "confirmed")).length;
  const notes = [
    waiting > 0 && t("pieces.notRead", { count: waiting }),
    uncertain > 0 && t("pieces.uncertain", { count: uncertain }),
    untitled > 0 && t("pieces.untitled", { count: untitled }),
  ].filter(Boolean);
  const outdated = job?.status === "completed" && zipOutdated(job, settings, data.state);
  return (
    <div className="space-y-4">
      {notes.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500 p-3 text-sm">
          <ul className="space-y-1">{notes.map((note) => <li key={String(note)}>{note}</li>)}</ul>
          <Button variant="outline" size="sm" onClick={onReview}>{t("pieces.step")}</Button>
        </div>
      )}
      <section className="space-y-4 rounded-xl border px-4 py-3">
        <label className="flex items-start gap-2 text-sm">
          <Checkbox className="mt-0.5" checked={!!settings.process_pages}
            onCheckedChange={(checked) => onSettingsChange({ process_pages: checked === true })} />
          <span>
            <span className="font-medium">{t("pieces.processPages")}</span>
            <span className="block text-muted-foreground">{t("pieces.processPagesHint")}</span>
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm">
          <Checkbox className="mt-0.5" checked={!!settings.combined_pdf}
            onCheckedChange={(checked) => onSettingsChange({ combined_pdf: checked === true })} />
          <span>
            <span className="font-medium">{t("pieces.combined")}</span>
            <span className="block text-muted-foreground">{t("pieces.combinedHint")}</span>
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm">
          <Checkbox className="mt-0.5" checked={!!settings.number_pieces}
            onCheckedChange={(checked) => onSettingsChange({ number_pieces: checked === true })} />
          <span>
            <span className="font-medium">{t("pieces.inOrder")}</span>
            <span className="block text-muted-foreground">{t("pieces.inOrderHint")}</span>
          </span>
        </label>
        {settings.process_pages && <ProcessingOptions settings={settings} onChange={onSettingsChange} />}
      </section>
      <details className="rounded-xl border px-4 py-3 text-sm">
        <summary className="cursor-pointer font-medium">{t("pieces.contents", { count: pieces.length })}</summary>
        <div className="mt-3 max-h-96 overflow-auto">
          <ExportTree files={pieces.map((piece) => ({
            path: piece.export_name, source: piece.filename, pages: piece.page_count,
            url: (page) => `${API_BASE_URL}${voiceFilePath(project, piece.filename)}/voice-preview/${page}?region=page`,
          }))} />
        </div>
      </details>
      {outdated && <p className="rounded-lg border border-amber-500 p-3 text-sm">{t("pieces.outdated")}</p>}
      <Button variant={job?.status === "completed" && !outdated ? "outline" : "default"}
        disabled={running || start.isPending || waiting > 0 || pieces.length === 0} onClick={() => start.mutate()}>
        {start.isPending ? <Loader2 className="animate-spin" /> : <FileArchive />}
        {t(job?.status === "completed" ? "scoreExport.again" : "scoreExport.create")}
      </Button>
      {job && (
        <Suspense fallback={<Loader2 className="mx-auto my-10 animate-spin" />}><JobView key={job.id} jobId={job.id} embedded /></Suspense>
      )}
    </div>
  );
}
