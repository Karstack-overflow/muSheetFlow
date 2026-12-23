import { type ReactNode, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, Check, ChevronDown, FileStack, Scissors, Trash2, ZoomIn } from "lucide-react";
import { toast } from "sonner";

import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { PART_ASSIGNMENT_FIELDS } from "@/lib/constants";
import { groupFilesBySource, looksLikeSet } from "@/lib/projectFiles";
import { forgetVoiceAnalyses, projectFilesDeleteMutationOptions, voiceFilePath } from "@/lib/queries";
import type { FileInfo, VoiceAssignment } from "@/lib/types";
import { cn } from "@/lib/utils";
import { assignmentName } from "@/lib/voiceReview";
import { queryClient } from "@/main";
import PagePreview from "../PagePreview";
import PartAssignmentFields from "../PartAssignmentFields";
import { NeutralBadge, WarningBadge } from "../StatusBadges";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { useAssignmentOptions } from "./useAssignmentOptions";
import VoiceReview from "./VoiceReview";

type Options = ReturnType<typeof useAssignmentOptions>;
const EMPTY: VoiceAssignment = { instrument: "", voice: "", key: "", clef: "" };
const needsSplit = (file: FileInfo) => !!file.draft || looksLikeSet(file);

/** The part a PDF holds, read from its first page and corrected here. */
function PartEditor({ project, file, options, onDone, children }: {
  project: string; file: FileInfo; options: Options; onDone: () => void; children: ReactNode;
}) {
  const { t } = useTranslation();
  const [value, setValue] = useState<VoiceAssignment>({ ...EMPTY, ...file.assignment });
  const [preview, setPreview] = useState(false);
  const path = voiceFilePath(project, file.filename);
  const save = useMutation({
    mutationFn: () => api.put(path + "/assignment", value),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["project-files", project] });
      onDone();
    },
    onError: (error) => toast.error(t("parts.saveError"), { description: serverMessage(error) }),
  });
  const changed = PART_ASSIGNMENT_FIELDS.some((field) => value[field].trim() !== (file.assignment?.[field] ?? ""));
  return (
    <form className="max-w-3xl space-y-3 py-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <button type="button" onClick={() => setPreview(true)}
        className="relative block w-full overflow-hidden rounded-md border bg-white outline-none hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50">
        <img src={`${API_BASE_URL}${path}/voice-preview/0?region=header`} alt={t("parts.header")} className="w-full" />
        <span className="absolute right-2 bottom-2 flex items-center gap-1 rounded-md bg-primary px-2 py-1 text-xs font-medium text-primary-foreground">
          <ZoomIn className="size-4" aria-hidden="true" />{t("parts.wholePages", { count: file.page_count ?? 1 })}
        </span>
      </button>
      {preview && (
        <PagePreview title={file.assignment ? assignmentName(file.assignment) : file.filename} description={file.assignment ? file.filename : undefined}
          urls={Array.from({ length: file.page_count ?? 1 }, (_, page) => `${API_BASE_URL}${path}/voice-preview/${page}?region=page`)}
          onClose={() => setPreview(false)} />
      )}
      <PartAssignmentFields value={value} options={options} className="grid-cols-2 sm:grid-cols-[2fr_1fr_1fr_1.5fr]"
        onChange={(field, next) => setValue((now) => ({ ...now, [field]: next }))} />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={!changed || save.isPending}><Check />{t("parts.apply")}</Button>
        {children}
      </div>
    </form>
  );
}

function PartRow({ project, file, nested, options, onReview }: {
  project: string; file: FileInfo; nested: boolean; options: Options; onReview: () => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const remove = useMutation({
    ...projectFilesDeleteMutationOptions(),
    onSuccess: () => {
      forgetVoiceAnalyses(project, file.filename);
      queryClient.invalidateQueries({ queryKey: ["project-files", project] });
      toast.success(t("files.deleted"));
    },
  });
  const split = (
    <Button type="button" variant={needsSplit(file) ? "default" : "outline"} size="sm" onClick={onReview}>
      <Scissors />{t(file.draft ? "parts.resume" : "files.splitVoices")}
    </Button>
  );
  return (
    <li className={cn("px-3 py-1.5", nested && "pl-10")}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="flex min-w-48 flex-1 items-center gap-2 rounded-md px-1 py-1.5 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50">
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} aria-hidden="true" />
          <span className="font-medium wrap-anywhere">{file.assignment ? assignmentName(file.assignment) : file.filename}</span>
          <span className="text-muted-foreground">
            {[file.assignment?.clef, file.page_count && t("review.pageCount", { count: file.page_count })].filter(Boolean).join(" · ")}
          </span>
        </button>
        {file.draft ? <WarningBadge>{t("parts.draft")}</WarningBadge>
          : !file.assignment && !needsSplit(file) && <NeutralBadge>{t("parts.automatic")}</NeutralBadge>}
        {!nested && split}
      </div>
      {open && (
        <PartEditor project={project} file={file} options={options} onDone={() => setOpen(false)}>
          {nested && (
            <>
              {split}
              <Button type="button" variant="destructive" size="sm" disabled={remove.isPending}
                onClick={() => remove.mutate({ projectName: project, files: [file.filename] })}>
                <Trash2 />{t("parts.remove")}
              </Button>
            </>
          )}
        </PartEditor>
      )}
    </li>
  );
}

/** Split sets by voices and assign the PDFs that hold a single part. */
export default function PartsStep({ project, files, targetLanguage, reviewing, onReview, onContinue }: {
  project: string;
  files: FileInfo[];
  targetLanguage: string;
  /** The PDF whose voices are being checked. */
  reviewing: string | null;
  onReview: (filename: string | null) => void;
  onContinue: () => void;
}) {
  const { t } = useTranslation();
  const options = useAssignmentOptions(targetLanguage);
  if (reviewing && files.some(({ filename }) => filename === reviewing)) {
    return (
      <VoiceReview key={reviewing} project={project} filename={reviewing} targetLanguage={targetLanguage}
        onClose={() => onReview(null)} />
    );
  }

  // A split score stays in the project, while the export reads its parts.
  const exported = files.filter((file) => !file.split_source).length;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <p className="max-w-3xl text-sm text-muted-foreground">{t("parts.description")}</p>
        <Button variant={files.some(needsSplit) ? "outline" : "default"} className="ml-auto" onClick={onContinue}>{t("files.continue")}<ArrowRight /></Button>
      </div>
      <ul className="divide-y rounded-xl border bg-card">
        {groupFilesBySource(files).map(({ file, nested }) => file.split_source ? (
          <li key={file.filename} className={cn("flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5", nested && "pl-10")}>
            <FileStack className="size-5 shrink-0 text-primary" aria-hidden="true" />
            <span className="font-medium wrap-anywhere">{file.filename}</span>
            <Badge variant="secondary">
              {t("files.splitInto", { count: files.filter((part) => part.source === file.filename).length })}
            </Badge>
            {file.draft && <WarningBadge>{t("parts.draft")}</WarningBadge>}
            <Button variant={file.draft ? "default" : "outline"} size="sm" className="ml-auto" onClick={() => onReview(file.filename)}>
              <Scissors />{t(file.draft ? "parts.resume" : "parts.splitAgain")}
            </Button>
          </li>
        ) : (
          <PartRow key={file.filename} project={project} file={file} nested={nested} options={options}
            onReview={() => onReview(file.filename)} />
        ))}
      </ul>
      <p className="text-sm text-muted-foreground">{t("files.exported", { count: exported })}</p>
    </div>
  );
}
