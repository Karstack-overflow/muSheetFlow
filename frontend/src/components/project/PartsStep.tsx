import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, Check, ChevronDown, FileStack, Scissors, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { PART_ASSIGNMENT_FIELDS } from "@/lib/constants";
import { groupFilesBySource } from "@/lib/projectFiles";
import { forgetVoiceAnalyses, projectFilesDeleteMutationOptions, voiceFilePath } from "@/lib/queries";
import type { FileInfo, VoiceAssignment } from "@/lib/types";
import { cn } from "@/lib/utils";
import { assignmentName } from "@/lib/voiceReview";
import { queryClient } from "@/main";
import PartAssignmentFields from "../PartAssignmentFields";
import { NeutralBadge, SuccessBadge, WarningBadge } from "../StatusBadges";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { useAssignmentOptions } from "./useAssignmentOptions";
import VoiceReview from "./VoiceReview";

type Options = ReturnType<typeof useAssignmentOptions>;
const EMPTY: VoiceAssignment = { instrument: "", voice: "", key: "", clef: "" };

/** Assign a PDF that already holds a single part. */
function AssignmentEditor({ project, file, options, onDone }: {
  project: string; file: FileInfo; options: Options; onDone: () => void;
}) {
  const { t } = useTranslation();
  const [value, setValue] = useState<VoiceAssignment>({ ...EMPTY, ...file.assignment });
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
    <form className="space-y-3 py-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <img src={`${API_BASE_URL}${path}/voice-preview/0?region=header`} alt={t("parts.header")}
        className="w-full max-w-3xl rounded-md border bg-white" />
      <PartAssignmentFields value={value} options={options} className="max-w-3xl grid-cols-2 sm:grid-cols-[2fr_1fr_1fr_1.5fr]"
        onChange={(field, next) => setValue((now) => ({ ...now, [field]: next }))} />
      <Button type="submit" size="sm" disabled={!changed || save.isPending}><Check />{t("parts.apply")}</Button>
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
  const name = file.assignment ? assignmentName(file.assignment) : file.filename;
  return (
    <li className={cn("px-3 py-1.5", nested && "pl-10")}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="flex min-w-48 flex-1 items-center gap-2 rounded-md px-1 py-1.5 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50">
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} aria-hidden="true" />
          <span className="font-medium wrap-anywhere">{name}</span>
          {file.assignment?.clef && <Badge variant="outline">{file.assignment.clef}</Badge>}
        </button>
        {file.draft ? <WarningBadge>{t("parts.draft")}</WarningBadge>
          : file.assignment ? <SuccessBadge>{t("parts.assigned")}</SuccessBadge>
            : <NeutralBadge>{t("parts.automatic")}</NeutralBadge>}
        {nested && (
          <Button variant="ghost" size="icon-sm" disabled={remove.isPending}
            aria-label={t("parts.remove", { name })} title={t("parts.remove", { name })}
            onClick={() => remove.mutate({ projectName: project, files: [file.filename] })}>
            <Trash2 />
          </Button>
        )}
        <Button variant={nested ? "ghost" : "secondary"} size={nested ? "icon-sm" : "sm"} onClick={onReview}
          aria-label={t(file.draft ? "parts.resume" : "files.splitVoices")}
          title={t(file.draft ? "parts.resume" : "files.splitVoices")}>
          <Scissors />{!nested && t(file.draft ? "parts.resume" : "files.splitVoices")}
        </Button>
      </div>
      {open && <AssignmentEditor project={project} file={file} options={options} onDone={() => setOpen(false)} />}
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
        <Button className="ml-auto" onClick={onContinue}>{t("files.continue")}<ArrowRight /></Button>
      </div>
      <ul className="divide-y rounded-xl border bg-card">
        {groupFilesBySource(files).map(({ file, nested }) => file.split_source ? (
          <li key={file.filename} className={cn("flex flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5", nested && "pl-10")}>
            <FileStack className="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span className="font-medium wrap-anywhere">{file.filename}</span>
            <Badge variant="secondary">
              {t("files.splitInto", { count: files.filter((part) => part.source === file.filename).length })}
            </Badge>
            {file.draft && <WarningBadge>{t("parts.draft")}</WarningBadge>}
            <Button variant="outline" size="sm" className="ml-auto" onClick={() => onReview(file.filename)}>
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
