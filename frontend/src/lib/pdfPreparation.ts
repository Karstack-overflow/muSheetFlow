export type PageRule = {
  /** Clockwise. All other fields describe the turned sheet. */
  rotation: 0 | 90 | 180 | 270;
  landscape_only: boolean;
  direction: "none" | "horizontal" | "vertical";
  position: number;
  keep: "both" | "first" | "second";
  margins: Record<"left" | "right" | "top" | "bottom", number>;
};

export type Preparation = { standard: PageRule; exceptions: Record<number, PageRule> };
export type PreparationInfo = {
  revision: string;
  page_count: number;
  has_draft: boolean;
  /** Unfinished splits of a book that a change of the layout discards. */
  book_drafts?: ("pieces" | "numbered")[];
  /** Width and height of the original sheets. */
  sizes: [number, number][];
  plan: Preparation;
};

export const wholePage: PageRule = {
  rotation: 0, landscape_only: false, direction: "none", position: 50, keep: "both",
  margins: { top: 0, bottom: 0, left: 0, right: 0 },
};

export function setRule(plan: Preparation, page: number, rule: PageRule): Preparation {
  return plan.exceptions[page]
    ? { ...plan, exceptions: { ...plan.exceptions, [page]: rule } }
    : { ...plan, standard: rule };
}

export function rotateRule(rule: PageRule, clockwise: boolean): PageRule {
  const { top, right, bottom, left } = rule.margins;
  return {
    ...rule,
    rotation: ((rule.rotation + (clockwise ? 90 : 270)) % 360) as PageRule["rotation"],
    margins: clockwise
      ? { top: left, right: top, bottom: right, left: bottom }
      : { top: right, right: bottom, bottom: left, left: top },
  };
}

/** The rule as it applies to a sheet: upright sheets may be excluded from the cut. */
export function ruleForSheet(rule: PageRule, [width, height]: [number, number]): PageRule {
  const landscape = rule.rotation % 180 ? height > width : width > height;
  return rule.landscape_only && !landscape ? { ...rule, direction: "none", keep: "both" } : rule;
}

export function sheetNumbers(plan: Preparation, sizes: [number, number][], page: number) {
  let next = 1;
  let first = 1;
  for (let i = 0; i < sizes.length; i++) {
    if (i === page) first = next;
    const rule = ruleForSheet(plan.exceptions[i] ?? plan.standard, sizes[i]);
    next += rule.direction !== "none" && rule.keep === "both" ? 2 : 1;
  }
  return { first, total: next - 1 };
}

export function cutPosition(fraction: number) {
  return Math.max(5, Math.min(95, Math.round(fraction * 200) / 2));
}

// Coordinates are percentages of the original image, including on rotated sheets.
export function regions({ margins, direction, position, keep }: PageRule) {
  const { top, bottom, left, right } = margins;
  const area = { top, left, width: 100 - left - right, height: 100 - top - bottom };
  if (direction === "none") return { area, parts: [area] };
  const height = area.height * position / 100;
  const width = area.width * position / 100;
  const parts = direction === "horizontal"
    ? [{ ...area, height }, { ...area, top: top + height, height: area.height - height }]
    : [{ ...area, width }, { ...area, left: left + width, width: area.width - width }];
  return { area, parts: keep === "both" ? parts : [parts[keep === "first" ? 0 : 1]] };
}

type Side = keyof PageRule["margins"];
const OPPOSITE: Record<Side, Side> = { top: "bottom", bottom: "top", left: "right", right: "left" };
const half = (value: number) => Math.round(value * 2) / 2;

/** At least a tenth of the sheet remains. */
export const maxMargin = ({ margins }: PageRule, side: Side) => 90 - margins[OPPOSITE[side]];

/** Move the trimmed frame without changing its size. */
export function moveFrame({ margins: { top, bottom, left, right } }: PageRule, dx: number, dy: number): PageRule["margins"] {
  const x = Math.max(0, Math.min(left + right, half(left + dx)));
  const y = Math.max(0, Math.min(top + bottom, half(top + dy)));
  return { left: x, right: left + right - x, top: y, bottom: top + bottom - y };
}

const PAPER = { a3: [297, 420], a4: [210, 297], a5: [148, 210], a6: [105, 148] } as const;
const MM = 72 / 25.4;

/** The paper of a finished page. Same rule as page_format in the backend. */
export function pageFormat(width: number, height: number) {
  const [short, long] = [width / MM, height / MM].sort((a, b) => a - b);
  const fits = ([w, h]: readonly [number, number], tolerance: number) => short <= w * tolerance && long <= h * tolerance;
  const name = fits(PAPER.a6, 1.05) ? "a6" : fits(PAPER.a5, 1.05) ? "a5"
    : !fits(PAPER.a4, 1.2) && fits(PAPER.a3, 1.2) ? "a3" : "a4";
  return { name, orientation: width > height ? "landscape" : "portrait" } as const;
}

const turnedSize = ({ rotation }: PageRule, [width, height]: [number, number]) =>
  rotation % 180 ? [height, width] as const : [width, height] as const;

/** The paper of the whole sheet as it is turned, before any cut. */
export const sheetFormat = (rule: PageRule, size: [number, number]) => pageFormat(...turnedSize(rule, size));

/** Width divided by height of an exported page, or nothing when it keeps its own size. Same rule as fit_to_page in the backend. */
export function outputRatio(outputFormat: string, width: number, height: number) {
  if (outputFormat === "As cropped") return undefined;
  const { name, orientation } = pageFormat(width, height);
  const [short, long] = outputFormat === "Automatic" ? PAPER[name] : outputFormat.startsWith("A5") ? PAPER.a5 : PAPER.a4;
  // Without an orientation of its own, the format follows each page.
  const landscape = outputFormat.includes(" ") ? outputFormat.endsWith("Landscape") : orientation === "landscape";
  return landscape ? long / short : short / long;
}

/** How far a centred page can grow before its print reaches the edge of the paper, relative to the size that fills it.
 *  Shares are those of the print on the page; ratios are width divided by height. Same rule as fit_to_page in the backend. */
export function pageScale(percent: number, page: number, cut: number, print?: { left: number; top: number; right: number; bottom: number }) {
  if (percent <= 100) return percent / 100;
  if (!print) return 1;
  // Size of the fitted page as shares of the paper.
  const width = Math.min(1, cut / page);
  const height = Math.min(1, page / cut);
  const reach = (from: number, to: number) => 2 * Math.max(0.5 - from, to - 0.5);
  return Math.max(1, Math.min(percent / 100,
    1 / (width * reach(print.left, print.right)), 1 / (height * reach(print.top, print.bottom))));
}

/** The different papers of the pages cut from one sheet. */
export function finishedFormats(rule: PageRule, size: [number, number]) {
  const [width, height] = turnedSize(rule, size);
  const formats = regions(ruleForSheet(rule, size)).parts.map((part) =>
    pageFormat(width * part.width / 100, height * part.height / 100));
  return formats.filter(({ name, orientation }, index) =>
    formats.findIndex((other) => other.name === name && other.orientation === orientation) === index);
}

/** Margins that leave a paper format around the centre of the current frame, for formats smaller than the sheet. */
export function paperFormats(rule: PageRule, size: [number, number]) {
  const [width, height] = turnedSize(rule, size);
  const { area } = regions({ ...rule, direction: "none", keep: "both" });
  const { a4, a5, a6 } = PAPER;
  return Object.entries({ a4, a5, a6 }).flatMap(([name, [short, long]]) =>
    ([["portrait", short, long], ["landscape", long, short]] as const).flatMap(([orientation, w, h]) => {
      // Scans are often a little narrower than their paper: up to a tenth may be missing on a side.
      if (width < w * MM * 0.9 || height < h * MM * 0.9) return [];
      const across = Math.max(0, half(100 - 100 * w * MM / width));
      const down = Math.max(0, half(100 - 100 * h * MM / height));
      // A scan of the format itself needs no cut, and scans are rarely exact.
      if (Math.max(across, down) < 3 || Math.max(across, down) > 90) return [];
      const left = Math.max(0, Math.min(across, half(area.left + area.width / 2 - (100 - across) / 2)));
      const top = Math.max(0, Math.min(down, half(area.top + area.height / 2 - (100 - down) / 2)));
      return [{
        name, orientation, margins: { left, right: across - left, top, bottom: down - top },
        active: rule.margins.left + rule.margins.right === across && rule.margins.top + rule.margins.bottom === down,
      }];
    }));
}
