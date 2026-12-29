import { useMemo, useRef, useState, type PointerEvent } from "react";
import { useTranslation } from "react-i18next";
import { GripHorizontal, GripVertical, Loader2 } from "lucide-react";
import { cutPosition, moveFrame, outputRatio, pageScale, regions, type PageRule } from "@/lib/pdfPreparation";
import { cn } from "@/lib/utils";

/** Shares of the sheet in percent. */
type Part = { left: number; top: number; width: number; height: number };

/** Bounds of the print within a part of the sheet, as shares of the part. Same limits as auto_tight_bbox in the backend. */
function printArea(image: HTMLImageElement, part: Part, partWidth: number) {
  const [x, y, width, height] = [
    image.naturalWidth * part.left / 100, image.naturalHeight * part.top / 100,
    image.naturalWidth * part.width / 100, image.naturalHeight * part.height / 100,
  ].map(Math.round);
  if (width < 1 || height < 1) return undefined;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return undefined;
  context.drawImage(image, x, y, width, height, 0, 0, width, height);
  const { data } = context.getImageData(0, 0, width, height);
  let [left, top, right, bottom, count] = [width, height, 0, 0, 0];
  for (let row = 0; row < height; row++) {
    for (let column = 0; column < width; column++) {
      const i = 4 * (row * width + column);
      if (0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2] >= 220) continue;
      count++;
      left = Math.min(left, column);
      right = Math.max(right, column + 1);
      top = Math.min(top, row);
      bottom = row + 1;
    }
  }
  if (count < 0.005 * width * height) return undefined;
  const border = 3 * 72 / 25.4 * width / partWidth; // 3 mm
  return {
    left: Math.max(0, left - border) / width, right: Math.min(width, right + border) / width,
    top: Math.max(0, top - border) / height, bottom: Math.min(height, bottom + border) / height,
  };
}

/** The notes on their finished page, in the size chosen for the export. */
function FinishedPart({ image, left, top, width, height, page, cut, percent, partWidth, url, label }: Part & {
  image?: HTMLImageElement;
  /** Width divided by height of the paper and of the notes. */
  page: number;
  cut: number;
  percent: number;
  partWidth: number;
  url: string;
  label: string;
}) {
  const enlarged = percent > 100;
  const print = useMemo(() => enlarged && image ? printArea(image, { left, top, width, height }, partWidth) : undefined,
    [enlarged, image, left, top, width, height, partWidth]);
  return (
    <div className="relative shrink-0 overflow-hidden"
      style={{ aspectRatio: cut, width: pageScale(percent, page, cut, print) * Math.min(100, 100 * cut / page) + "%" }}>
      <img alt={label} src={url} className="absolute max-w-none"
        style={{ width: 10000 / width + "%", left: -100 * left / width + "%", top: -100 * top / height + "%" }} />
    </div>
  );
}

export default function SheetPreview({ url, rule, first, result, outputFormat = "As cropped", percent = 100, size = [1, 1], edgeGrip, onPosition, onMove }: {
  url: string;
  rule: PageRule;
  /** Number of the first page on the sheet, or nothing while all sheets are shown at once. */
  first?: number;
  result: boolean;
  /** Page size of the export, shown in the result. */
  outputFormat?: string;
  /** Size of the notes on the finished page. */
  percent?: number;
  /** Width and height of the original sheet. */
  size?: [number, number];
  /** Keep the centre of a book heading readable while moving the line. */
  edgeGrip?: boolean;
  onPosition: (position: number) => void;
  onMove: (margins: PageRule["margins"]) => void;
}) {
  const { t } = useTranslation();
  const [ratio, setRatio] = useState(0);
  const loaded = ratio > 0;
  const [failed, setFailed] = useState(false);
  const { area, parts } = regions(rule);
  const [image, setImage] = useState<HTMLImageElement>();
  const [sheetWidth, sheetHeight] = rule.rotation % 180 ? [size[1], size[0]] : size;
  const horizontal = rule.direction === "horizontal";
  const discardedEdge = horizontal
    ? (rule.keep === "first" ? "top" : "bottom")
    : (rule.keep === "first" ? "left" : "right");
  const drag = (event: PointerEvent<HTMLDivElement>) => {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
    const bounds = event.currentTarget.parentElement!.getBoundingClientRect();
    onPosition(cutPosition(horizontal
      ? (event.clientY - bounds.top) / bounds.height
      : (event.clientX - bounds.left) / bounds.width));
  };
  const trimmed = Object.values(rule.margins).some(Boolean);
  const start = useRef<{ x: number; y: number; rule: PageRule }>(undefined);
  const move = (event: PointerEvent<HTMLDivElement>) => {
    if (!start.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
    const bounds = event.currentTarget.parentElement!.getBoundingClientRect();
    onMove(moveFrame(start.current.rule, (event.clientX - start.current.x) * 100 / bounds.width,
      (event.clientY - start.current.y) * 100 / bounds.height));
  };
  if (failed) return <p role="alert">{t("voiceSplit.previewError")}</p>;

  return (
    <>
      {!loaded && <Loader2 className="size-6 animate-spin" aria-label={t("preparation.loading")} />}
      <div className={result ? "hidden" : "relative max-w-full overflow-hidden rounded-sm shadow-md select-none"}>
        <img src={url} draggable={false} alt={t("preparation.original")} onLoad={({ currentTarget }) => {
          setRatio(currentTarget.naturalWidth / currentTarget.naturalHeight);
          setImage(currentTarget);
        }}
          onError={() => setFailed(true)} className="block max-h-[45vh] md:max-h-[68vh] max-w-full bg-white" />
        {loaded && <>
          {first !== undefined && parts.map(({ left, top, width, height }, i) => (
            <div key={i} className="pointer-events-none absolute overflow-hidden"
              style={{ left: left + "%", top: top + "%", width: width + "%", height: height + "%" }}>
              <span className="absolute top-1 left-1 rounded bg-teal-800 px-1.5 py-0.5 text-xs font-medium text-white">
                {first + i}
              </span>
            </div>
          ))}
          <div className={cn("absolute shadow-[0_0_0_2000px_rgba(15,23,42,0.6)]",
            trimmed && "cursor-move touch-none outline-2 outline-teal-600")}
            onPointerDown={(event) => {
              if (!trimmed) return;
              start.current = { x: event.clientX, y: event.clientY, rule };
              event.currentTarget.setPointerCapture(event.pointerId);
            }} onPointerMove={move}
            style={{ top: area.top + "%", left: area.left + "%", width: area.width + "%", height: area.height + "%" }}>
            {rule.keep !== "both" && (
              <div className="absolute inset-0 bg-slate-900/60" style={{
                [discardedEdge]:
                  (rule.keep === "first" ? rule.position : 100 - rule.position) + "%",
              }} />
            )}
            {rule.direction !== "none" && (
              <div aria-hidden="true" onPointerDown={(e) => {
                e.stopPropagation();
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
                onPointerMove={drag} className={"absolute flex touch-none items-center justify-center " + (horizontal
                  ? "h-8 w-full -translate-y-1/2 cursor-row-resize"
                  : "h-full w-8 -translate-x-1/2 cursor-col-resize")}
                style={{ [horizontal ? "top" : "left"]: rule.position + "%" }}>
                <div className={"absolute bg-teal-600 ring-1 ring-white " + (horizontal ? "h-0.5 w-full" : "h-full w-0.5")} />
                <span className={cn("relative rounded-full bg-teal-700 p-1 text-white shadow ring-1 ring-white", edgeGrip && "mr-auto ml-1")}>
                  {horizontal ? <GripHorizontal className="h-4 w-7" /> : <GripVertical className="h-7 w-4" />}
                </span>
              </div>
            )}
          </div>
        </>}
      </div>
      {result && loaded && (
        <div className="flex w-full flex-col gap-4 self-start">
          {parts.map(({ left, top, width, height }, i) => {
            const cut = ratio * width / height;
            const page = outputRatio(outputFormat, sheetWidth * width / 100, sheetHeight * height / 100) ?? cut;
            return <figure key={i} className="space-y-1">
              <figcaption className="text-center text-xs font-medium">{t("voiceSplit.page", { n: (first ?? 1) + i })}</figcaption>
              <div className="mx-auto flex items-center justify-center overflow-hidden rounded-sm bg-white shadow-md"
                style={{ aspectRatio: page, maxWidth: 55 * page + "vh" }}>
                <FinishedPart image={image} left={left} top={top} width={width} height={height} page={page} cut={cut}
                  percent={outputFormat === "As cropped" ? 100 : percent} partWidth={sheetWidth * width / 100}
                  url={url} label={t("voiceSplit.page", { n: (first ?? 1) + i })} />
              </div>
            </figure>;
          })}
        </div>
      )}
    </>
  );
}
