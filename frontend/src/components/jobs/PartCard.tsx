import { useTranslation } from "react-i18next";
import { Check, Download, RotateCcw, ZoomIn } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
import type { partAssignmentOptions } from "@/lib/constants";
import type { JobResult } from "@/lib/types";
import { assignmentName, hasInstrument, needsReview } from "@/lib/voiceReview";
import { cn } from "@/lib/utils";
import PartAssignmentFields from "@/components/PartAssignmentFields";
import RememberTerm from "@/components/RememberTerm";
import { NeutralBadge, SuccessBadge, WarningBadge } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

function previewUrl(jobId: string, part: JobResult) {
  return `${API_BASE_URL}/exports/${jobId}/${part.temp_file.replace(".pdf", "_thumb.jpg")}`;
}

function downloadUrl(jobId: string, part: JobResult) {
  const instrument = [part.instrument, part.voice].filter(Boolean).join(" ");
  const params = new URLSearchParams({ temp_file: part.temp_file, instrument, key: part.key || "" });
  return `${API_BASE_URL}/jobs/${jobId}/download_single?${params}`;
}

/** One finished part in a job: the head of its first page, its assignment and its review state. */
export default function PartCard({ jobId, part, options, language, previewOffset, onChange, onReviewed, onPreview }: {
  jobId: string;
  part: JobResult;
  options: ReturnType<typeof partAssignmentOptions>;
  language: string;
  previewOffset: { top: number; left: number };
  onChange: (changes: Partial<JobResult>) => void;
  onReviewed: (reviewed: boolean) => void;
  onPreview: () => void;
}) {
  const { t } = useTranslation();
  const open = needsReview(part);
  const name = hasInstrument(part) ? assignmentName(part) : t("review.unknown");

  return (
    <section aria-label={part.original_filename}
      className={cn("flex flex-col overflow-hidden rounded-xl border bg-card", open && "border-amber-500/50", part.excluded && "bg-muted/40")}>
      <button type="button" onClick={onPreview} aria-label={t("review.enlarge", { name })}
        className="group/preview relative h-40 w-full overflow-hidden border-b bg-white outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset">
        <img src={previewUrl(jobId, part)} alt="" className="absolute w-[700px] max-w-none"
          style={{ top: -previewOffset.top, left: -previewOffset.left }} />
        {(part.page_count ?? 0) > 1 && (
          <span className="absolute bottom-2 left-2 rounded-md bg-black/70 px-1.5 py-0.5 text-xs text-white">
            {t("review.pageCount", { count: part.page_count })}
          </span>
        )}
        <span className="absolute right-2 bottom-2 rounded-md bg-primary p-1 text-primary-foreground opacity-0 transition-opacity group-hover/preview:opacity-100 group-focus-visible/preview:opacity-100">
          <ZoomIn className="size-4" aria-hidden="true" />
        </span>
      </button>

      <div className="flex grow flex-col gap-3 p-4">
        <header className="space-y-1">
          <div className="flex items-start justify-between gap-2">
            <h2 className="font-semibold">{name}</h2>
            {part.excluded ? <NeutralBadge>{t("review.excluded")}</NeutralBadge>
              : open ? <WarningBadge>{t("review.check")}</WarningBadge>
                : <SuccessBadge>{t("review.checked")}</SuccessBadge>}
          </div>
          <p className="truncate text-xs text-muted-foreground" title={part.original_filename}>{part.original_filename}</p>
          {part.zip_path && (
            <p className="text-xs break-all text-muted-foreground">{part.archive} / {part.zip_path}</p>
          )}
          <ul className="text-xs text-muted-foreground">
            <li>{t(`review.origin.${part.assignment_source || "ocr"}`)}</li>
            {part.evidence?.map(({ origin, label }) => (
              <li key={origin}>{t(`review.origin.${origin}`)}: {label}</li>
            ))}
          </ul>
          {part.duplicate_of && (
            <p className="text-sm text-amber-700 dark:text-amber-400">{t("review.duplicate", { file: part.duplicate_of })}</p>
          )}
        </header>

        <PartAssignmentFields value={part} options={options} className="grid-cols-2"
          onChange={(field, value) => onChange({ [field]: value, reviewed: false })} />
        {options.instrument.includes(part.instrument) && (part.assignment_source !== "confirmed" || part.reviewed === false) && (
          <RememberTerm language={language} instrument={part.instrument} hint={part.raw_ocr || part.label_text || ""} />
        )}

        <Label className="font-normal">
          <Checkbox checked={!part.excluded} onCheckedChange={(checked) => onChange({ excluded: checked !== true })} />
          {t("review.include")}
        </Label>
        <footer className="mt-auto flex items-center gap-2">
          <Button variant={open ? "default" : "outline"} className="grow" disabled={!hasInstrument(part) || part.excluded}
            onClick={() => onReviewed(open)}>
            {open ? <Check /> : <RotateCcw />}
            {t(open ? "voiceSplit.markReviewed" : "voiceSplit.reopenReview")}
          </Button>
          <Button variant="outline" size="icon" nativeButton={false}
            aria-label={t("jobDetail.downloadSingleVoice")} title={t("jobDetail.downloadSingleVoice")}
            render={<a href={downloadUrl(jobId, part)} download />}>
            <Download />
          </Button>
        </footer>
      </div>
    </section>
  );
}
