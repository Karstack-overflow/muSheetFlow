import { useRef, useState } from "react";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ChevronDown, Folder, Loader2, Save } from "lucide-react";
import { toast } from "sonner";
import { queryClient } from "@/main";
import { api, serverMessage } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import {
  completeRegisters, folderNames, folderOf, instrumentNames, renameFolder, setFolder, sortByFolder,
} from "@/lib/exportFolders";
import { exportSettingsQueryOptions, useExportSettings } from "@/lib/exportSettings";
import { readSettingsFile, settingsFile, type ExportSettings } from "@/lib/exportSettingsFile";
import { mappingsQueryOptions } from "@/lib/queries";
import { windBandPreset } from "@/lib/registerPreset";
import PartAssignmentInput from "./PartAssignmentInput";
import { WarningBadge } from "./StatusBadges";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

/** Renames on Enter or when the field is left: every keystroke would be a folder of its own. */
function FolderName({ name, count, onRename }: { name: string; count: number; onRename: (name: string) => void }) {
  const { t } = useTranslation();
  const [typed, setTyped] = useState(name);
  const commit = () => {
    const next = typed.trim();
    if (!next) setTyped(name);
    else if (next !== name) onRename(next);
  };
  return (
    <li className="flex items-center gap-2">
      <Folder className="size-4 shrink-0 text-primary" aria-hidden="true" />
      <Input value={typed} maxLength={120} aria-label={t("folders.rename", { name })}
        onChange={(event) => setTyped(event.target.value)} onBlur={commit}
        onKeyDown={(event) => { if (event.key === "Enter") commit(); }} />
      <span className="w-28 shrink-0 text-sm text-muted-foreground">{t("folders.instruments", { count })}</span>
    </li>
  );
}

/** The folder each instrument gets in the ZIP, and how the files are named. */
export default function ExportFoldersEditor() {
  const { settings, isError } = useExportSettings();
  const { t } = useTranslation();
  if (isError) return <p role="alert">{t("folders.loadError")}</p>;
  if (!settings) return <Loader2 className="mx-auto my-10 animate-spin" />;
  return <Editor saved={settings} />;
}

function Editor({ saved }: { saved: ExportSettings }) {
  const { t, i18n } = useTranslation();
  const { data: mappings } = useSuspenseQuery(mappingsQueryOptions());
  const [edits, setEdits] = useState<ExportSettings | null>(null);
  const settings = edits ?? saved;
  const { registers } = settings;
  const change = (changes: Partial<ExportSettings>) => setEdits({ ...settings, ...changes });
  const fileInput = useRef<HTMLInputElement>(null);

  const save = useMutation({
    mutationFn: async (next: ExportSettings) => (await api.put<ExportSettings>("/export-settings", {
      ...next, registers: completeRegisters(next.registers, mappings),
    })).data,
    onSuccess: (stored, sent) => {
      queryClient.setQueryData(exportSettingsQueryOptions().queryKey, stored);
      setEdits((now) => (now === sent ? null : now));
      toast.success(t("folders.saved"));
    },
    onError: (error) => toast.error(t("folders.saveError"), { description: serverMessage(error) }),
  });

  const language = i18n.language.startsWith("de") ? "Deutsch" : "English";
  // The saved folders decide the order, so a row stays in place while its folder is edited.
  const rows = sortByFolder(instrumentNames(mappings, { ...saved.registers, ...registers }, language), saved.registers);
  const folders = folderNames(registers);
  const missing = rows.filter((names) => !folderOf(registers, names).trim()).length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("folders.description")}</p>
        <Button size="lg" className="ml-auto" disabled={!edits || save.isPending}
          onClick={() => save.mutate(settings)}>
          {save.isPending ? <Loader2 className="animate-spin" /> : <Save />}
          {t("mapping.save")}
        </Button>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("folders.byInstrument")}</CardTitle>
            <CardDescription>{t("folders.byInstrumentHint")}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {missing > 0 && (
              <WarningBadge>{t("folders.missing", { count: missing, folder: settings.default_register })}</WarningBadge>
            )}
            <ul className="space-y-2">
              {rows.map((names) => (
                <li key={names[0]} className="grid grid-cols-2 items-center gap-2 text-sm">
                  <span className="wrap-anywhere">{names[0]}</span>
                  <PartAssignmentInput label={t("folders.folderOf", { name: names[0] })} options={folders}
                    value={folderOf(registers, names)}
                    onChange={(folder) => change({ registers: setFolder(registers, names, folder) })} />
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("folders.folders")}</CardTitle>
              <CardDescription>{t("folders.foldersHint")}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <ul className="space-y-2">
                {folders.map((name) => (
                  <FolderName key={name} name={name}
                    count={rows.filter((names) => folderOf(registers, names) === name).length}
                    onRename={(next) => change({ registers: renameFolder(registers, name, next) })} />
                ))}
              </ul>
              <Label className="grid gap-1">
                {t("scoreExport.default_register")}
                <Input value={settings.default_register} maxLength={120}
                  onChange={(event) => change({ default_register: event.target.value })} />
              </Label>
              <Button variant="outline" size="sm" onClick={() => change(windBandPreset(i18n.language))}>
                {t("scoreExport.windBandPreset")}
              </Button>
            </CardContent>
          </Card>
          <Card>
            <CardContent>
              <details className="group">
                <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium">
                  <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden="true" />
                  {t("folders.templates")}
                </summary>
                <div className="space-y-3 pt-4">
                  {(["filename_template", "folder_template"] as const).map((field) => (
                    <Label key={field} className="grid gap-1">
                      {t(`scoreExport.${field}`)}
                      <Input value={settings[field]} maxLength={240}
                        onChange={(event) => change({ [field]: event.target.value })} />
                    </Label>
                  ))}
                  <p className="text-xs text-muted-foreground">
                    {t("scoreExport.placeholders")} <code>title, composer, arranger, instrument, register, voice, key, clef, archive_id</code>
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" size="sm"
                      onClick={() => downloadFile("musheetflow-export-settings.json", settingsFile(settings))}>
                      {t("scoreExport.saveSettings")}
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => fileInput.current?.click()}>
                      {t("scoreExport.loadSettings")}
                    </Button>
                    <input ref={fileInput} type="file" accept="application/json,.json" hidden
                      onChange={async (event) => {
                        const file = event.target.files?.[0];
                        event.target.value = "";
                        if (!file) return;
                        const loaded = readSettingsFile(await file.text());
                        if (!loaded) {
                          toast.error(t("scoreExport.invalidSettings"));
                          return;
                        }
                        setEdits(loaded);
                        toast.info(t("folders.loaded"));
                      }} />
                  </div>
                </div>
              </details>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
