import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import PageNavigation from "./PageNavigation";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";

/** The pages of a part, large enough to read. */
export default function PagePreview({ title, description, urls, start = 0, onClose }: {
  title: string;
  description?: string;
  urls: string[];
  start?: number;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [page, setPage] = useState(start);
  const [done, setDone] = useState<{ url: string; failed: boolean }>();
  const scroller = useRef<HTMLDivElement>(null);
  const url = urls[page];
  const state = done?.url === url ? done : undefined;
  const show = (next: number) => {
    if (next < 0 || next >= urls.length) return;
    setPage(next);
    scroller.current?.scrollTo({ top: 0 });
  };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="flex h-[95vh] flex-col sm:max-w-5xl" onKeyDown={(event) => {
        if (event.key === "ArrowLeft") show(page - 1);
        if (event.key === "ArrowRight") show(page + 1);
      }}>
        <DialogHeader>
          <DialogTitle className="pr-8 wrap-anywhere">{title}</DialogTitle>
          <DialogDescription className="line-clamp-2 wrap-anywhere">{description}</DialogDescription>
          {urls.length > 1 && <PageNavigation page={page} total={urls.length} onChange={show} />}
        </DialogHeader>
        <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto" tabIndex={0}>
          {!state && <Loader2 className="mx-auto my-10 animate-spin" aria-label={t("preparation.loading")} />}
          {state?.failed
            ? <p role="alert">{t("voiceSplit.previewError")}</p>
            : <img key={url} src={url} alt={t("review.pageOf", { page: page + 1, total: urls.length })}
              className={state ? "w-full rounded-md border bg-white" : "hidden"}
              onLoad={() => setDone({ url, failed: false })} onError={() => setDone({ url, failed: true })} />}
        </div>
      </DialogContent>
    </Dialog>
  );
}
