import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, FileMusic, FilePlus, FileStack, FolderPlus, Loader2, Trash2, UploadCloud } from "lucide-react";
import { toast } from "sonner";

import { groupFilesBySource } from "@/lib/projectFiles";
import { forgetVoiceAnalyses, projectFilesDeleteMutationOptions } from "@/lib/queries";
import type { FileInfo } from "@/lib/types";
import { cn, formatFileSize } from "@/lib/utils";
import { assignmentName } from "@/lib/voiceReview";
import { queryClient } from "@/main";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { useFileUpload } from "./useFileUpload";

function FileRow({ file, name, partCount, pieces, selected, onSelect }: {
  file: FileInfo;
  name: string;
  partCount: number;
  pieces: boolean;
  selected: boolean;
  onSelect: (selected: boolean) => void;
}) {
  const { t, i18n } = useTranslation();
  const Icon = file.split_source ? FileStack : FileMusic;
  return (
    <li className="flex items-center gap-3 px-3 py-2.5 hover:bg-muted/40">
      <Checkbox aria-label={t("files.select", { name: file.filename })} checked={selected}
        onCheckedChange={(checked) => onSelect(checked === true)} />
      <Icon className="size-5 shrink-0 text-primary" aria-hidden="true" />
      <div className="min-w-0 grow">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium wrap-anywhere">
            {name}
          </span>
          {file.split_source && <Badge variant="secondary">{t(pieces ? "book.split" : "files.splitInto", { count: partCount })}</Badge>}
          {file.prepared && <Badge variant="outline">{t("preparation.active")}</Badge>}
        </div>
        <p className="text-xs text-muted-foreground wrap-anywhere">
          {[name !== file.filename && file.filename, file.page_count && t("review.pageCount", { count: file.page_count }),
            formatFileSize(file.size, i18n.language)].filter(Boolean).join(" · ")}
        </p>
      </div>
    </li>
  );
}

export default function FileList({ project, files, pieces = false, onContinue }: {
  project: string;
  files: FileInfo[];
  /** Allow folders with loose pieces and books. */
  pieces?: boolean;
  onContinue: () => void;
}) {
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const { t } = useTranslation();

  const refreshFiles = () => {
    forgetVoiceAnalyses(project);
    queryClient.invalidateQueries({ queryKey: ["project-files", project], refetchType: "all" });
  };
  const { getRootProps, getInputProps, isDragActive, open, folderProps, openFolder, isUploading, progress } =
    useFileUpload(project, refreshFiles, pieces ? files.map((file) => file.filename) : undefined);
  const removeFiles = useMutation({
    ...projectFilesDeleteMutationOptions(),
    onSuccess: () => {
      refreshFiles();
      toast.success(t("files.deleted"));
      setSelected(new Set());
    },
  });

  const select = (filename: string, add: boolean) =>
    setSelected((prev) => new Set(add ? [...prev, filename] : [...prev].filter((name) => name !== filename)));

  // Parts made from a score are listed with their assignment in the next steps.
  const uploaded = groupFilesBySource(files).flatMap(({ file, nested }) => nested ? [] : [file]);
  const uploadButton = (
    <>
      <Button variant={files.length ? "outline" : "default"} disabled={isUploading} onClick={open}>
        {isUploading ? <Loader2 className="animate-spin" /> : <FilePlus />}
        {isUploading ? t("upload.uploading", { progress }) : t("upload.addPdfs")}
      </Button>
      {pieces && (
        <Button variant="outline" disabled={isUploading} onClick={openFolder}><FolderPlus />{t("upload.addFolder")}</Button>
      )}
    </>
  );

  return (
    <div {...getRootProps()} className={cn("space-y-4 rounded-2xl", isDragActive && "outline-2 outline-offset-4 outline-primary outline-dashed")}>
      <input {...getInputProps()} aria-label={t("upload.addPdfs")} />
      {pieces && <input {...folderProps} aria-label={t("upload.addFolder")} />}
      {files.length === 0 ? (
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed px-6 py-16 text-center">
          <span className="rounded-full bg-primary/10 p-4 text-primary"><UploadCloud className="size-8" aria-hidden="true" /></span>
          <div className="max-w-md space-y-1">
            <h2 className="text-lg font-semibold">{t("files.emptyTitle")}</h2>
            <p className="text-muted-foreground">{t(pieces ? "pieces.empty" : "files.empty")}</p>
          </div>
          <div className="flex flex-wrap justify-center gap-2">{uploadButton}</div>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Checkbox aria-label={t("files.selectAll")} className="mx-3"
              checked={selected.size === uploaded.length}
              indeterminate={selected.size > 0 && selected.size < uploaded.length}
              onCheckedChange={(checked) => setSelected(new Set(checked ? uploaded.map((file) => file.filename) : []))} />
            <span className="text-muted-foreground">
              {selected.size > 0
                ? t("files.selected", { selected: selected.size, total: uploaded.length })
                : t("files.uploaded", { count: uploaded.length })}
            </span>
            {selected.size > 0 && (
              <Button variant="destructive" size="sm" disabled={removeFiles.isPending}
                onClick={() => removeFiles.mutate({ projectName: project, files: [...selected] })}>
                <Trash2 />
                {t("files.deleteSelected")}
              </Button>
            )}
            <div className="ml-auto flex flex-wrap gap-2">
              {uploadButton}
              <Button onClick={onContinue}>{t("files.next")}<ArrowRight /></Button>
            </div>
          </div>
          <ul className="divide-y rounded-xl border bg-card">
            {uploaded.map((file) => (
              <FileRow pieces={pieces} key={file.filename} file={file}
                name={file.assignment && !pieces ? assignmentName(file.assignment) : file.filename} selected={selected.has(file.filename)}
                partCount={files.filter((part) => part.source === file.filename).length}
                onSelect={(add) => select(file.filename, add)} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
