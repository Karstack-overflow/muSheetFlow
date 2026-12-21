import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, Crop, FileMusic, FileStack, Scissors, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { groupFilesBySource } from "@/lib/projectFiles";
import { projectFilesDeleteMutationOptions, projectSettingsQueryOptions } from "@/lib/queries";
import type { FileInfo } from "@/lib/types";
import { cn, formatFileSize } from "@/lib/utils";
import { assignmentName } from "@/lib/voiceReview";
import { queryClient } from "@/main";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import FileUpload from "./FileUpload";
import PreparePdfDialog from "./PreparePdfDialog";
import SplitByVoicesDialog from "./SplitByVoicesDialog";

function FileDetails({ file, partCount }: { file: FileInfo; partCount: number }) {
  const { t, i18n } = useTranslation();
  const created = new Date(file.created_at).toLocaleString(i18n.language, { dateStyle: "short", timeStyle: "short" });
  return (
    <div className="min-w-0 grow basis-40">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium wrap-anywhere">
          {file.assignment ? assignmentName(file.assignment) : file.filename}
        </span>
        {file.assignment?.clef && <Badge variant="outline">{file.assignment.clef}</Badge>}
        {file.split_source && <Badge variant="secondary">{t("files.splitInto", { count: partCount })}</Badge>}
        {file.prepared && <Badge variant="outline">{t("preparation.active")}</Badge>}
      </div>
      <p className="text-xs text-muted-foreground wrap-anywhere">
        {file.assignment && `${file.filename} · `}{formatFileSize(file.size)} · {created}
      </p>
    </div>
  );
}

export default function FileList({
  project,
  files,
  onContinue,
}: {
  project: string;
  files: FileInfo[];
  onContinue: () => void;
}) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [prepareFile, setPrepareFile] = useState<string | null>(null);
  const [splitFile, setSplitFile] = useState<{ filename: string; revision?: string } | null>(null);
  const { t } = useTranslation();
  const { data: settings } = useQuery(projectSettingsQueryOptions(project));

  const refreshFiles = () => queryClient.invalidateQueries({ queryKey: ["project-files", project], refetchType: "all" });
  const removeFiles = useMutation({
    ...projectFilesDeleteMutationOptions(),
    onSuccess: () => {
      refreshFiles();
      toast.success(t("files.deleted"));
      setSelected(new Set());
    },
  });

  const toggle = (filename: string, checked: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(filename);
      else next.delete(filename);
      return next;
    });

  // A split score stays in the project, while the export reads its parts.
  const exported = files.filter((file) => !file.split_source).length;

  return (
    <div className="space-y-4">
      {files.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <Checkbox aria-label={t("files.selectAll")} className="mx-3"
            checked={selected.size === files.length}
            indeterminate={selected.size > 0 && selected.size < files.length}
            onCheckedChange={(checked) => setSelected(new Set(checked ? files.map((file) => file.filename) : []))} />
          {selected.size > 0 ? (
            <>
              <span className="text-muted-foreground">
                {t("files.selected", { selected: selected.size, total: files.length })}
              </span>
              <Button variant="destructive" size="sm" disabled={removeFiles.isPending}
                onClick={() => removeFiles.mutate({ projectName: project, files: [...selected] })}>
                <Trash2 />
                {t("files.deleteSelected")}
              </Button>
            </>
          ) : (
            <span className="text-muted-foreground">{t("files.exported", { count: exported })}</span>
          )}
          <div className="ml-auto flex flex-wrap gap-2">
            <FileUpload project={project} variant="outline" onUploadComplete={refreshFiles} />
            <Button onClick={onContinue}>
              {t("files.continue")}
              <ArrowRight />
            </Button>
          </div>
        </div>
      )}

      {files.length === 0 ? (
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed px-6 py-16 text-center">
          <span className="rounded-full bg-primary/10 p-4 text-primary"><FileMusic className="size-8" aria-hidden="true" /></span>
          <div className="max-w-md space-y-1">
            <h2 className="text-lg font-semibold">{t("files.emptyTitle")}</h2>
            <p className="text-muted-foreground">{t("files.empty")}</p>
          </div>
          <FileUpload project={project} onUploadComplete={refreshFiles} />
        </div>
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          {groupFilesBySource(files).map(({ file, nested }) => (
            <li key={file.filename}
              className={cn("flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5 hover:bg-muted/40", nested && "pl-10")}>
              <Checkbox aria-label={t("files.select", { name: file.filename })} checked={selected.has(file.filename)}
                onCheckedChange={(checked) => toggle(file.filename, checked === true)} />
              {file.split_source
                ? <FileStack className="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                : <FileMusic className="size-5 shrink-0 text-primary" aria-hidden="true" />}
              <FileDetails file={file} partCount={files.filter((part) => part.source === file.filename).length} />
              <div className="ml-auto flex gap-1">
                <Button variant="ghost" size={nested ? "icon-sm" : "sm"} onClick={() => setPrepareFile(file.filename)}
                  aria-label={t("preparation.title")} title={t("preparation.title")}>
                  <Crop />{!nested && t("preparation.title")}
                </Button>
                <Button variant={nested ? "ghost" : "secondary"} size={nested ? "icon-sm" : "sm"}
                  onClick={() => setSplitFile({ filename: file.filename })}
                  aria-label={t("files.splitVoices")} title={t("files.splitVoices")}>
                  <Scissors />{!nested && t("files.splitVoices")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {prepareFile && (
        <PreparePdfDialog project={project} filename={prepareFile}
          onClose={() => setPrepareFile(null)}
          onContinue={(revision) => {
            setSplitFile({ filename: prepareFile, revision });
            setPrepareFile(null);
          }}
        />
      )}
      {splitFile && (
        <SplitByVoicesDialog
          project={project}
          filename={splitFile.filename}
          revision={splitFile.revision}
          targetLanguage={settings?.target_language ?? "Deutsch"}
          open
          onOpenChange={(open) => {
            if (!open) setSplitFile(null);
          }}
        />
      )}
    </div>
  );
}
