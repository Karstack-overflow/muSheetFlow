import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Folder, ListTree, Loader2, Package } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import { windBandPreset } from "@/lib/registerPreset";
import {
  fromStoredSettings, readSettingsFile, settingsFile, storedSettings, type StoredExportSettings,
} from "@/lib/exportSettingsFile";
import type { JobResult } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

// Settings of versions that kept them in the browser; read until settings are saved on the server.
const storageKey = "musheetflow.export-templates";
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
type Preferences = {
  filename_template: string;
  folder_template: string;
  default_register: string;
  registerLines: string;
};
type Assignment = Pick<JobResult, "instrument" | "voice" | "key" | "clef">;
type Payload = {
  assignments: Record<string, Assignment>;
  options: Partial<Metadata> & Omit<Preferences, "registerLines"> & {
    registers: Record<string, string>;
    original_filename: string | null;
    archive_id: string;
  };
};
type Preview = {
  preview_id: string;
  metadata_conflicts: (keyof Metadata)[];
  manifest: { voices: { path: string; source: string }[]; original: { path: string } | null };
};

function readPreferences(language: string, stored: unknown): Preferences {
  const fromServer = fromStoredSettings(stored);
  if (fromServer) return fromServer;
  const defaults = {
    filename_template: "{title} - {instrument} {voice}.pdf",
    folder_template: "{register}",
    ...windBandPreset(language),
  };
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? "{}");
    // Settings saved without any register mapping get the wind band preset.
    const keys = (Object.keys(defaults) as (keyof Preferences)[]).filter((key) =>
      saved?.registerLines?.trim() || (key !== "registerLines" && key !== "default_register"));
    for (const key of keys) {
      if (typeof saved?.[key] === "string") defaults[key] = saved[key];
    }
  } catch {
    // Settings still work when browser storage is unavailable.
  }
  return defaults;
}

function parseRegisters(text: string) {
  const entries: [string, string][] = [];
  const seen = new Set<string>();
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const [instrument, register, ...rest] = line.split("=").map((part) => part.trim());
    const key = instrument.toLowerCase();
    if (!instrument || !register || rest.length || seen.has(key)) return null;
    entries.push([instrument, register]);
    seen.add(key);
  }
  return Object.fromEntries(entries);
}

function groupByFolder<Entry extends { path: string }>(entries: Entry[]) {
  const folders = new Map<string, Entry[]>();
  for (const entry of entries) {
    const folder = entry.path.slice(0, entry.path.lastIndexOf("/"));
    folders.set(folder, [...(folders.get(folder) ?? []), entry]);
  }
  return [...folders].sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }));
}

function apiError(error: unknown, fallback: string) {
  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)
    ?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

export default function ScoreExportDialog({
  jobId, results, hasZip, onComplete, onInclude,
}: {
  jobId: string;
  // An existing ZIP makes its download the main action.
  hasZip: boolean;
  results: JobResult[];
  onComplete: (saved: JobResult[]) => void;
  onInclude: (index: number, include: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  // Settings live on the server, so every browser and device uses the same ones.
  const stored = useQuery({
    queryKey: ["export-settings"],
    queryFn: async () => (await api.get<StoredExportSettings | null>("/export-settings")).data,
    enabled: open,
  });
  const [edited, setPreferences] = useState<Preferences | null>(null);
  const preferences = edited ?? readPreferences(i18n.language, stored.data);
  const saveSettings = useMutation({
    mutationFn: async (settings: StoredExportSettings) =>
      (await api.put<StoredExportSettings>("/export-settings", settings)).data,
    onSuccess: (settings) => queryClient.setQueryData(["export-settings"], settings),
    onError: (cause) => setError(apiError(cause, t("scoreExport.settingsNotSaved"))),
  });
  const [metadata, setMetadata] = useState<Partial<Metadata>>({});
  const [editedArchiveId, setArchiveId] = useState<string | null>(null);
  const [original, setOriginal] = useState("");
  const [preview, setPreview] = useState<{ data: Preview; payload: Payload } | null>(null);
  const [error, setError] = useState("");
  const settingsInput = useRef<HTMLInputElement>(null);
  const jobUrl = `/jobs/${encodeURIComponent(jobId)}`;
  const defaults = useQuery({
    queryKey: ["jobs", jobId, "export-defaults"],
    queryFn: async () => (await api.get<Defaults>(`${jobUrl}/export-defaults`)).data,
    enabled: open,
  });
  const previewMutation = useMutation({
    mutationFn: async (payload: Payload) => {
      const response = await api.post<Preview>(`${jobUrl}/export-preview`, payload);
      return { data: response.data, payload };
    },
    onSuccess: (plan) => {
      setPreview(plan);
      // The current export proceeds even if the settings cannot be saved.
      saveSettings.mutate(storedSettings(preferences, plan.payload.options.registers));
    },
    onError: (cause) => setError(apiError(cause, t("scoreExport.error"))),
  });
  const exportMutation = useMutation({
    mutationFn: async (plan: { data: Preview; payload: Payload }) => {
      // Keep the corrections, review marks and selection behind this ZIP in the job,
      // so the review shows them again after a reload or for a later ZIP.
      await api.post(`${jobUrl}/results`, results);
      return api.post(`${jobUrl}/finalize`, { ...plan.payload, preview_id: plan.data.preview_id });
    },
    onSuccess: () => {
      setOpen(false);
      onComplete(results);
    },
    onError: (cause) => {
      setPreview(null);
      setError(apiError(cause, t("scoreExport.error")));
    },
  });
  const archiveId = editedArchiveId ?? defaults.data?.archive_id ?? "";
  const busy = previewMutation.isPending || exportMutation.isPending;
  const registers = parseRegisters(preferences.registerLines);
  const metadataConflicts = preview?.data.metadata_conflicts ??
    defaults.data?.metadata_conflicts.filter((field) => metadata[field] === undefined) ?? [];
  const included = results.filter((result) => !result.excluded);
  const originalChoices = [
    { value: "", label: t("scoreExport.noOriginal") },
    ...(defaults.data?.originals ?? []).map(({ filename }) => ({ value: filename, label: filename })),
  ];
  const folders = groupByFolder(preview?.data.manifest.voices ?? []);
  const names = new Map(results.map((result) => [result.temp_file, result.original_filename]));

  function clearPreview() {
    setPreview(null);
    setError("");
  }

  function previewPaths() {
    clearPreview();
    if (!registers) return;
    const { filename_template, folder_template, default_register } = preferences;
    const assignments = Object.fromEntries(included.map(({ temp_file, instrument, voice, key, clef }) => [
      temp_file, { instrument, voice, key, clef },
    ]));
    previewMutation.mutate({
      assignments,
      options: { filename_template, folder_template, default_register, ...metadata, registers, original_filename: original || null, archive_id: archiveId },
    });
  }

  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (busy) return;
      clearPreview();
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
        <div className="-mx-4 grid min-h-0 gap-4 overflow-y-auto px-4 py-1">
        {!!defaults.data?.outdated_files?.length && (
          <p role="alert" className="rounded-lg bg-amber-500/10 p-3 text-sm">
            {t("scoreExport.outdated", {
              count: defaults.data.outdated_files.length,
              files: defaults.data.outdated_files.join(", "),
            })}
          </p>
        )}
        <fieldset disabled={busy} className="grid gap-4">
          <div className="grid gap-3 sm:grid-cols-2">
            {fields.map((field) => (
              <Label key={field} className="grid gap-1">
                {t(`scoreExport.${field}`)}
                <Input
                  maxLength={500}
                  value={metadata[field] ?? defaults.data?.metadata[field] ?? ""}
                  onChange={(event) => {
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
          </div>
          {metadataConflicts.length > 0 && (
            <p role="status" className="rounded-lg bg-amber-500/10 p-3 text-sm">
              {t("scoreExport.metadataConflict", {
                fields: metadataConflicts.map((field) => t(`scoreExport.${field}`)).join(", "),
              })}
            </p>
          )}
          <details className="space-y-3">
            <summary className="cursor-pointer text-sm font-medium">{t("scoreExport.templates")}</summary>
            {(["filename_template", "folder_template", "default_register"] as const).map((field) => (
              <Label key={field} className="grid gap-1">
                {t(`scoreExport.${field}`)}
                <Input value={preferences[field]} maxLength={field === "default_register" ? 120 : 240}
                  onChange={(event) => {
                    setPreferences({ ...preferences, [field]: event.target.value });
                    clearPreview();
                  }}
                />
              </Label>
            ))}
            <p className="text-xs text-muted-foreground">
              {t("scoreExport.placeholders")} <code>title, composer, arranger, instrument, register, voice, key, clef, archive_id</code>
            </p>
            <Label className="grid gap-1">
              {t("scoreExport.registers")}
              <Textarea rows={8} value={preferences.registerLines} placeholder={t("scoreExport.registerExample")}
                onChange={(event) => {
                  setPreferences({ ...preferences, registerLines: event.target.value });
                  clearPreview();
                }}
              />
            </Label>
            {!registers && <p role="alert" className="text-sm text-destructive">{t("scoreExport.invalidRegisters")}</p>}
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => {
                setPreferences({ ...preferences, ...windBandPreset(i18n.language) });
                clearPreview();
              }}>
                {t("scoreExport.windBandPreset")}
              </Button>
              <Button type="button" variant="outline" size="sm" disabled={!registers} onClick={() => {
                if (!registers) return;
                downloadFile("musheetflow-export-settings.json", settingsFile(preferences, registers));
              }}>
                {t("scoreExport.saveSettings")}
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={() => settingsInput.current?.click()}>
                {t("scoreExport.loadSettings")}
              </Button>
              <input ref={settingsInput} type="file" accept="application/json,.json" hidden
                onChange={async (event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (!file) return;
                  const loaded = readSettingsFile(await file.text());
                  if (!loaded) {
                    setError(t("scoreExport.invalidSettings"));
                    return;
                  }
                  setError("");
                  setPreferences(loaded);
                  clearPreview();
                  const loadedRegisters = parseRegisters(loaded.registerLines);
                  if (loadedRegisters) saveSettings.mutate(storedSettings(loaded, loadedRegisters));
                }}
              />
            </div>
          </details>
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
        </fieldset>
        {(error || defaults.isError) && <p role="alert" className="text-sm text-destructive">{error || t("scoreExport.error")}</p>}
        {preview && (
          <section className="space-y-2" ref={(node) => node?.scrollIntoView({ block: "nearest" })}>
            <h3 className="font-medium">{t("scoreExport.contents")}</h3>
            <div className="space-y-3 rounded-xl border bg-muted/30 p-3 text-sm">
              {folders.map(([folder, voices]) => (
                <div key={folder}>
                  <p className="flex items-center gap-2 font-medium">
                    <Folder className="size-4 text-primary" aria-hidden="true" />
                    <span className="break-all">{folder}</span>
                    <span className="font-normal text-muted-foreground">{voices.length}</span>
                  </p>
                  <ul className="ml-2 border-l pl-4">
                    {voices.map((voice) => (
                      <li key={voice.path} className="break-all" title={names.get(voice.source)}>
                        {voice.path.slice(folder.length + 1)}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {preview.data.manifest.original && <p className="break-all">{preview.data.manifest.original.path}</p>}
              <p className="text-muted-foreground">manifest.json · {t("scoreExport.manifest")}</p>
            </div>
          </section>
        )}
        </div>
        <DialogFooter>
          {/* The ZIP is written from the paths shown, so they come first. */}
          {preview ? (
            <Button onClick={() => exportMutation.mutate(preview)} disabled={busy || metadataConflicts.length > 0}>
              {exportMutation.isPending ? <Loader2 className="animate-spin" /> : <Package />}
              {t("scoreExport.create")}
            </Button>
          ) : (
            <Button onClick={previewPaths} disabled={busy || included.length === 0 || !registers}>
              {previewMutation.isPending ? <Loader2 className="animate-spin" /> : <ListTree />}
              {t("scoreExport.preview")}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
