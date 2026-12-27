import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink, ListTree, Loader2, Package, Pencil } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "@tanstack/react-router";
import ExportTree from "../ExportTree";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { completeRegisters } from "@/lib/exportFolders";
import { exportSettingsQueryOptions, resolveExportSettings } from "@/lib/exportSettings";
import type { ExportSettings } from "@/lib/exportSettingsFile";
import { mappingsQueryOptions, projectSettingsMutationOptions, projectSettingsQueryOptions, voiceFilePath } from "@/lib/queries";
import type { JobResult } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const fields = ["title", "composer", "arranger", "publisher"] as const;
type Metadata = Record<(typeof fields)[number], string>;
type Defaults = {
  metadata: Metadata;
  archive_id: string;
  metadata_conflicts: (keyof Metadata)[];
  originals: { filename: string; split_source: boolean }[];
  // PDFs added, removed or changed in the project since this job read it.
  outdated_files?: string[];
};
type Assignment = Pick<JobResult, "instrument" | "voice" | "key" | "clef">;
type Payload = {
  assignments: Record<string, Assignment>;
  options: Partial<Metadata> & ExportSettings & {
    original_filename: string | null;
    archive_id: string;
  };
};
type Preview = {
  preview_id: string;
  metadata_conflicts: (keyof Metadata)[];
  renamed_sources?: string[];
  original_pages?: number;
  manifest: { voices: { path: string; source: string }[]; original: { path: string; source: string } | null };
};

export default function ScoreExportDialog({
  jobId, project, results, openCount, hasZip, onComplete, onInclude,
}: {
  jobId: string;
  project: string;
  // Parts nobody has checked yet.
  openCount: number;
  // An existing ZIP makes its download the main action.
  hasZip: boolean;
  results: JobResult[];
  onComplete: (saved: JobResult[]) => void;
  onInclude: (index: number, include: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const [metadata, setMetadata] = useState<Partial<Metadata>>({});
  const [editing, setEditing] = useState(false);
  const [editedArchiveId, setArchiveId] = useState<string | null>(null);
  const [original, setOriginal] = useState("");
  const [preview, setPreview] = useState<{ data: Preview; payload: Payload } | null>(null);
  const [error, setError] = useState("");
  const jobUrl = `/jobs/${encodeURIComponent(jobId)}`;
  const defaults = useQuery({
    queryKey: ["jobs", jobId, "export-defaults"],
    queryFn: async () => (await api.get<Defaults>(`${jobUrl}/export-defaults`)).data,
    enabled: open,
  });
  const previewMutation = useMutation({
    mutationFn: async ({ assignments }: Pick<Payload, "assignments">) => {
      // Read again each time: the folders may just have been changed in another tab.
      const [stored, mappings] = await Promise.all([
        queryClient.fetchQuery(exportSettingsQueryOptions()), queryClient.fetchQuery(mappingsQueryOptions()),
      ]);
      const settings = resolveExportSettings(stored, i18n.language);
      const payload: Payload = {
        assignments,
        options: {
          ...settings, registers: completeRegisters(settings.registers, mappings),
          ...metadata, original_filename: original || null, archive_id: archiveId,
        },
      };
      const response = await api.post<Preview>(`${jobUrl}/export-preview`, payload);
      return { data: response.data, payload };
    },
    onSuccess: setPreview,
    onError: (cause) => setError(serverMessage(cause)),
  });
  const saveDetails = useMutation(projectSettingsMutationOptions());
  // What was entered here also belongs to the project, so the next ZIP starts with it.
  const keepDetails = async () => {
    const entered = { ...metadata, ...(editedArchiveId !== null && { archive_id: editedArchiveId }) };
    if (!Object.keys(entered).length) return;
    try {
      const settings = await queryClient.fetchQuery(projectSettingsQueryOptions(project));
      await saveDetails.mutateAsync({ projectName: project, settings: { ...settings, ...entered } });
    } catch {
      // The project was deleted; the ZIP is complete without it.
    }
  };
  const exportMutation = useMutation({
    scope: { id: `job-results-${jobId}` },
    mutationFn: async (plan: { data: Preview; payload: Payload }) => {
      // Keep the corrections, review marks and selection behind this ZIP in the job,
      // so the review shows them again after a reload or for a later ZIP.
      await api.post(`${jobUrl}/results`, results);
      return api.post(`${jobUrl}/finalize`, { ...plan.payload, preview_id: plan.data.preview_id });
    },
    onSuccess: async ({ data }) => {
      if (!data.detached) await keepDetails();
      setOpen(false);
      onComplete(results);
    },
    onError: (cause) => {
      setPreview(null);
      setError(serverMessage(cause));
    },
  });
  const archiveId = editedArchiveId ?? defaults.data?.archive_id ?? "";
  const busy = previewMutation.isPending || exportMutation.isPending;
  const metadataConflicts = preview?.data.metadata_conflicts ??
    defaults.data?.metadata_conflicts.filter((field) => metadata[field] === undefined) ?? [];
  // Entered once with the notes; here they are only checked, unless the PDFs disagree.
  const showFields = editing || metadataConflicts.length > 0;
  const included = results.filter((result) => !result.excluded);
  const originalChoices = [
    { value: "", label: t("scoreExport.noOriginal") },
    ...(defaults.data?.originals ?? []).map(({ filename }) => ({ value: filename, label: filename })),
  ];
  const bySource = new Map(results.map((result) => [result.temp_file, result]));
  const renamed = new Set(preview?.data.renamed_sources);
  const originalFile = preview?.data.manifest.original;
  const contents = preview && !preview.data.metadata_conflicts.length;

  function clearPreview() {
    setPreview(null);
    setError("");
  }

  function previewPaths() {
    clearPreview();
    const assignments = Object.fromEntries(included.map(({ temp_file, instrument, voice, key, clef }) => [
      temp_file, { instrument, voice, key, clef },
    ]));
    previewMutation.mutate({ assignments });
  }

  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (busy) return;
      clearPreview();
      setEditing(false);
      setOpen(next);
    }}>
      <DialogTrigger render={
        <Button variant={hasZip ? "outline" : "default"} disabled={results.length === 0}>
          <Package />
          {t(hasZip ? "scoreExport.again" : "scoreExport.open")}
        </Button>
      } />
      <DialogContent className="flex max-h-[94vh] flex-col overflow-hidden sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{t("scoreExport.open")}</DialogTitle>
          <DialogDescription>{t("scoreExport.description")}</DialogDescription>
        </DialogHeader>
        <div key={contents ? "preview" : "settings"} className="-mx-4 grid min-h-0 grid-cols-1 gap-4 overflow-y-auto px-4 py-1">
        {!!defaults.data?.outdated_files?.length && (
          <p role="alert" className="rounded-lg bg-amber-500/10 p-3 text-sm">
            {t("scoreExport.outdated", {
              count: defaults.data.outdated_files.length,
              files: defaults.data.outdated_files.join(", "),
            })}
          </p>
        )}
        {openCount > 0 && (
          <p role="status" className="rounded-lg bg-amber-500/10 p-3 text-sm">{t("scoreExport.openParts", { count: openCount })}</p>
        )}
        {!contents && <fieldset disabled={busy} className="grid min-w-0 gap-4">
          {!showFields && defaults.data && (
            <section aria-labelledby="export-details" className="rounded-xl border px-4 py-3 text-sm">
              <div className="flex items-center justify-between gap-2">
                <h3 id="export-details" className="font-medium">{t("workDetails.heading")}</h3>
                <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><Pencil />{t("scoreExport.change")}</Button>
              </div>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                {[
                  ...fields.map((field) => ({ field, value: metadata[field] ?? defaults.data.metadata[field] })),
                  { field: "archiveId", value: archiveId } as const,
                ].map(({ field, value }) => (
                  <Fragment key={field}>
                    <dt className="text-muted-foreground">{t(`scoreExport.${field}`)}</dt>
                    <dd className="wrap-anywhere">{value || "–"}</dd>
                  </Fragment>
                ))}
              </dl>
            </section>
          )}
          {showFields && <div className="grid gap-3 sm:grid-cols-2">
            {fields.map((field) => (
              <Label key={field} className="grid gap-1">
                {t(`scoreExport.${field}`)}
                <Input
                  maxLength={500}
                  value={metadata[field] ?? defaults.data?.metadata[field] ?? ""}
                  onChange={(event) => {
                    setEditing(true); // Stay open once a conflict is resolved.
                    setMetadata({ ...metadata, [field]: event.target.value });
                    clearPreview();
                  }}
                />
              </Label>
            ))}
            <Label className="grid gap-1">
              {t("scoreExport.archiveId")}
              <Input maxLength={120} value={archiveId} onChange={(event) => {
                setArchiveId(event.target.value);
                clearPreview();
              }} />
            </Label>
          </div>}
          {metadataConflicts.length > 0 && (
            <p role="status" className="rounded-lg bg-amber-500/10 p-3 text-sm">
              {t("scoreExport.metadataConflict", {
                fields: metadataConflicts.map((field) => t(`scoreExport.${field}`)).join(", "),
              })}
            </p>
          )}
          <Label className="grid gap-1">
            {t("scoreExport.original")}
            <Select value={original} items={originalChoices} disabled={busy}
              onValueChange={(filename) => {
                setOriginal(filename ?? "");
                clearPreview();
              }}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                {originalChoices.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
              </SelectContent>
            </Select>
          </Label>
          <details className="space-y-2">
            <summary className="cursor-pointer text-sm font-medium">
              {t("scoreExport.selected", { count: included.length, total: results.length })}
            </summary>
            {results.map((result, index) => (
              <Label key={result.temp_file} className="gap-2">
                <Checkbox checked={!result.excluded}
                  onCheckedChange={(checked) => {
                    onInclude(index, checked === true);
                    clearPreview();
                  }}
                />
                <span className="break-all">{result.original_filename}</span>
              </Label>
            ))}
          </details>
        </fieldset>}
        {/* A new tab keeps what was entered here. */}
        {!contents && <Link to="/mapping" search={{ tab: "folders" }} target="_blank" onClick={clearPreview}
          className="inline-flex w-fit items-center gap-1.5 text-sm text-primary underline-offset-4 hover:underline">
          <ExternalLink className="size-4" aria-hidden="true" /> {t("scoreExport.editFolders")}
        </Link>}
        {(error || defaults.isError) && <p role="alert" className="text-sm text-destructive">{error || t("scoreExport.error")}</p>}
        {contents && <ExportTree manifest files={[
          ...preview.data.manifest.voices.map(({ source, path }) => ({
            path, source: bySource.get(source)?.original_filename ?? source,
            pages: bySource.get(source)?.page_count, renamed: renamed.has(source),
            url: (page: number) => `${API_BASE_URL}${jobUrl}/files/${encodeURIComponent(source)}/pages/${page}`,
          })),
          ...(originalFile ? [{
            ...originalFile, pages: preview.data.original_pages,
            url: (page: number) => `${API_BASE_URL}${voiceFilePath(project, originalFile.source)}/voice-preview/${page}?region=original`,
          }] : []),
        ]} />}
        </div>
        <DialogFooter>
          {contents && <Button variant="outline" onClick={clearPreview} disabled={busy}>
            <ArrowLeft />{t("scoreExport.back")}
          </Button>}
          {contents ? (
            <Button onClick={() => exportMutation.mutate(preview)} disabled={busy || metadataConflicts.length > 0}>
              {exportMutation.isPending ? <Loader2 className="animate-spin" /> : <Package />}
              {t("scoreExport.create")}
            </Button>
          ) : (
            <Button onClick={previewPaths} disabled={busy || included.length === 0}>
              {previewMutation.isPending ? <Loader2 className="animate-spin" /> : <ListTree />}
              {t("scoreExport.preview")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
