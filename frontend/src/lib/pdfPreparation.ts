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
