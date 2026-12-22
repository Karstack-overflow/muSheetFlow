import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
import type { JobResult } from "@/lib/types";
import { Button } from "../ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "../ui/sheet";

/** All pages of a finished part, as they go into the ZIP. */
export default function PartPreview({ jobId, part, onClose }: {
  jobId: string;
  part: JobResult;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [page, setPage] = useState(0);
  const [failedUrl, setFailedUrl] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const total = part.page_count ?? 1;
  const label = t("review.pageOf", { page: page + 1, total });
  const url = `${API_BASE_URL}/jobs/${jobId}/files/${encodeURIComponent(part.temp_file)}/pages/${page}`;
  const show = (next: number) => {
    if (next < 0 || next >= total) return;
    setPage(next);
    scroller.current?.scrollTo({ top: 0 });
  };

  return (
    <Sheet open onOpenChange={(open) => { if (!open) onClose(); }}>
      <SheetContent className="min-w-full md:min-w-3/4 lg:min-w-1/2" onKeyDown={(event) => {
        if (event.key === "ArrowLeft") show(page - 1);
        if (event.key === "ArrowRight") show(page + 1);
      }}>
        <SheetHeader>
          <SheetTitle className="pr-8 break-words">{part.original_filename}</SheetTitle>
          <SheetDescription>{part.raw_ocr && t("jobDetail.ocrText", { text: part.raw_ocr })}</SheetDescription>
          {total > 1 && (
            <div className="flex items-center gap-2">
              <Button variant="outline" size="icon" disabled={page === 0} onClick={() => show(page - 1)}
                aria-label={t("review.previousPage")} title={t("review.previousPage")}>
                <ChevronLeft />
              </Button>
              <span className="text-sm tabular-nums" aria-live="polite">{label}</span>
              <Button variant="outline" size="icon" disabled={page === total - 1} onClick={() => show(page + 1)}
                aria-label={t("review.nextPage")} title={t("review.nextPage")}>
                <ChevronRight />
              </Button>
            </div>
          )}
        </SheetHeader>
        <div ref={scroller} className="overflow-y-auto px-4 pb-4">
          {failedUrl === url
            ? <p role="alert">{t("voiceSplit.previewError")}</p>
            : <img src={url} alt={label} className="w-full rounded-md border bg-white" onError={() => setFailedUrl(url)} />}
        </div>
      </SheetContent>
    </Sheet>
  );
}
