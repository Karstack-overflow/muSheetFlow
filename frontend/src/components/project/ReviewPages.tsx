import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ArrowLeftToLine, ArrowRightToLine, Columns2, FileX, Loader2, Maximize2, Minus, Plus, RotateCcw, Scissors } from "lucide-react";
import type { ReviewGroup } from "@/lib/voiceReview";
import { cn } from "@/lib/utils";
import PageNavigation from "../PageNavigation";
import { Button } from "../ui/button";

type Page = ReviewGroup["pages"][number];

function Sheet({ page, url, zoom, onSelect, onPreview }: {
  page: Page; url: string; zoom: number; onSelect?: () => void; onPreview: () => void;
}) {
  const { t } = useTranslation();
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  return (
    <div className="relative min-w-0 flex-1">
      <div className="h-[clamp(11rem,calc(100dvh-33rem),36rem)] overflow-auto rounded-md border bg-white shadow-sm max-sm:h-44"
        tabIndex={0} aria-label={t("voiceSplit.page", { n: page.page + 1 })}>
        {state === "loading" && <Loader2 className="absolute inset-0 m-auto animate-spin text-teal-700" aria-label={t("preparation.loading")} />}
        {state === "error" ? <p className="p-4 text-neutral-800" role="alert">{t("voiceSplit.previewError")}</p> :
          <img src={url} alt={t("voiceSplit.page", { n: page.page + 1 })}
            className={cn("mx-auto max-w-none", page.skipped && "opacity-40")} style={{ width: zoom + "%" }}
            onLoad={() => setState("ready")} onError={() => setState("error")} />}
      </div>
      <Button variant="outline" size="icon" className="absolute right-3 bottom-3 shadow-sm dark:bg-slate-800 dark:hover:bg-slate-700" onClick={onPreview}
        aria-label={t("voiceSplit.enlargePage", { n: page.page + 1 })} title={t("voiceSplit.enlargePage", { n: page.page + 1 })}>
        <Maximize2 />
      </Button>
      {onSelect && <button type="button" className="absolute bottom-3 left-3 rounded bg-slate-900/85 px-2 py-1 text-xs text-white hover:bg-slate-900"
        onClick={onSelect}>{t("voiceSplit.page", { n: page.page + 1 })}</button>}
      {page.skipped && <span className="pointer-events-none absolute inset-x-0 top-1/2 bg-slate-900/80 text-center text-sm text-white">
        {t("voiceSplit.skipped")}
      </span>}
    </div>
  );
}

/** Full-resolution pages load only for the current view. Tools always affect the selected page. */
export default function ReviewPages({ pages, urls, index, onSelect, onPreview, onSkipPage, onMovePage, onSplit,
  canMoveBack, canMoveOn }: {
  pages: Page[];
  urls: string[];
  index: number;
  onSelect: (index: number) => void;
  onPreview: (index: number) => void;
  onSkipPage: (index: number) => void;
  onMovePage: (index: number, direction: -1 | 1) => void;
  onSplit?: (index: number) => void;
  canMoveBack: boolean;
  canMoveOn: boolean;
}) {
  const { t } = useTranslation();
  const [zoom, setZoom] = useState(100);
  const [compare, setCompare] = useState(false);
  const page = pages[index];
  if (!page) return <p className="p-4">{t("voiceSplit.noPages")}</p>;
  const pair = compare && pages.length > 1;
  const first = pair ? Math.min(index, pages.length - 2) : index;
  return (
    <div className="border-y bg-muted/60">
      <div className="flex flex-wrap items-center justify-between gap-1 px-3 py-1.5">
        {pages.length > 1
          ? <PageNavigation page={index} total={pages.length} onChange={onSelect} />
          : <span className="font-medium">{t("voiceSplit.preview")}</span>}
        <div className="flex items-center gap-1">
          {pages.length > 1 && <Button variant={pair ? "default" : "outline"} size="icon" aria-pressed={pair}
            title={t("voiceSplit.compare")} aria-label={t("voiceSplit.compare")} onClick={() => setCompare(!compare)}>
            <Columns2 />
          </Button>}
          <Button size="icon" variant="ghost" aria-label={t("voiceSplit.zoomOut")} disabled={zoom === 75}
            onClick={() => setZoom(zoom - 25)}><Minus /></Button>
          <Button size="sm" variant="ghost" className="w-12 tabular-nums" title={t("voiceSplit.resetZoom")}
            onClick={() => setZoom(100)}>{zoom}%</Button>
          <Button size="icon" variant="ghost" aria-label={t("voiceSplit.zoomIn")} disabled={zoom === 300}
            onClick={() => setZoom(zoom + 25)}><Plus /></Button>
        </div>
      </div>
      <div className="flex gap-2 px-3">
        {(pair ? [first, first + 1] : [first]).map((i) => (
          <div className={cn("min-w-0 flex-1 rounded-md", pair && i === index && "ring-2 ring-primary")} key={urls[i]}>
            <Sheet page={pages[i]} url={urls[i]} zoom={zoom} onSelect={pair ? () => onSelect(i) : undefined} onPreview={() => onPreview(i)} />
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-1 px-2 py-1.5">
        <span className="ml-1 font-medium">{t("voiceSplit.page", { n: page.page + 1 })}</span>
        {([-1, 1] as const).map((direction) => {
          const label = t(direction === -1 ? "voiceSplit.moveLeft" : "voiceSplit.moveRight");
          return <Button key={direction} variant="ghost" size="icon-sm" disabled={direction === -1 ? !canMoveBack : !canMoveOn}
            title={label} aria-label={label} onClick={() => onMovePage(index, direction)}>
            {direction === -1 ? <ArrowLeftToLine /> : <ArrowRightToLine />}
          </Button>;
        })}
        {page.inferred && !page.skipped && <span className="text-xs text-muted-foreground">{t("voiceSplit.inferredPage")}</span>}
        <div className="ml-auto flex flex-wrap gap-1">
          {onSplit && index > 0 && <Button variant="ghost" size="sm" onClick={() => onSplit(index)}
            aria-label={t("voiceSplit.splitFromPage", { n: page.page + 1 })}>
            <Scissors /> {t("voiceSplit.splitHere")}
          </Button>}
          <Button variant="ghost" size="sm" onClick={() => onSkipPage(index)}
            aria-label={t(page.skipped ? "voiceSplit.keepPageNumber" : "voiceSplit.skipPageNumber", { n: page.page + 1 })}>
            {page.skipped ? <RotateCcw /> : <FileX />}
            {t(page.skipped ? "voiceSplit.keepPage" : "voiceSplit.skipPage")}
          </Button>
        </div>
      </div>
    </div>
  );
}
