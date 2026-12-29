import { useEffect, useRef } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { CheckCircle2, CircleDashed, CircleHelp, Copy, ListFilter, ScanLine } from "lucide-react";
import { isExported, isOpenForReview, isUnknown, pageRange, type ReviewGroup } from "@/lib/voiceReview";
import { cn } from "@/lib/utils";
import { Button } from "../ui/button";

export function partTitle(group: ReviewGroup, t: TFunction) {
  if (group.kind === "blank") return t("voiceSplit.kinds.blank");
  return !group.name || isUnknown(group.name) ? t("voiceSplit.noInstrument") : group.name;
}

export default function VoiceQueue({ groups, doubles, rows, active, filtered, openCount, onFilter, onSelect }: {
  groups: ReviewGroup[];
  /** Parts whose name occurs more than once. */
  doubles: Map<ReviewGroup, unknown>;
  rows: number[];
  active: number;
  filtered: boolean;
  openCount: number;
  onFilter: () => void;
  onSelect: (index: number) => void;
}) {
  const { t } = useTranslation();
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const parent = list.current;
    const item = parent?.querySelector<HTMLElement>('[aria-current="true"]');
    if (!parent || !item) return;
    // Keep the selected row visible without moving the whole project page.
    const reveal = () => {
      const box = parent.getBoundingClientRect();
      const row = item.getBoundingClientRect();
      if (parent.scrollWidth > parent.clientWidth) {
        parent.scrollLeft += row.left - box.left - (box.width - row.width) / 2;
      }
      if (row.top < box.top) parent.scrollTop += row.top - box.top;
      if (row.bottom > box.bottom) parent.scrollTop += row.bottom - box.bottom;
    };
    const observer = new ResizeObserver(reveal);
    observer.observe(parent);
    return () => observer.disconnect();
  }, [active, filtered, rows.length]);

  return (
    <nav aria-label={t("project.parts")} className="flex min-w-0 flex-col overflow-hidden rounded-xl border bg-card @3xl:relative">
      <div className="flex items-center justify-between gap-1 border-b px-3 py-2">
        <h3 className="font-semibold">{t("project.parts")}</h3>
        <Button size="sm" variant={filtered ? "default" : "secondary"} aria-pressed={filtered}
          disabled={!openCount} onClick={onFilter}>
          <ListFilter />{t("voiceSplit.onlyOpen")} ({openCount})
        </Button>
      </div>
      <div ref={list} className="flex gap-1 overflow-auto p-1.5 @3xl:absolute @3xl:inset-x-0 @3xl:top-11 @3xl:bottom-0 @3xl:flex-col">
        {rows.map((i) => {
          const group = groups[i];
          const status = !isExported(group) ? "excluded" : isOpenForReview(group) ? "open" : group.reviewed ? "reviewed" : "ready";
          const Icon = { open: CircleHelp, ready: ScanLine, reviewed: CheckCircle2, excluded: CircleDashed }[status];
          return (
            <button type="button" key={i} aria-current={i === active} onClick={() => onSelect(i)}
              className={cn("flex w-48 shrink-0 items-center gap-2 rounded-lg border border-transparent px-2.5 py-2 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring @3xl:w-full",
                active === i ? "border-primary/30 bg-primary/10 text-primary" : "hover:bg-muted")}>
              <Icon className={cn("size-4 shrink-0", {
                open: "text-amber-700 dark:text-amber-400", ready: "text-primary", reviewed: "text-green-700 dark:text-green-400",
                excluded: "text-muted-foreground",
              }[status])} aria-hidden="true" />
              <span className="min-w-0">
                <span className="block truncate font-semibold" title={partTitle(group, t)}>{partTitle(group, t)}</span>
                <span className="flex items-center gap-1 text-xs text-muted-foreground">
                  {group.pages.length ? t("voiceSplit.page", { n: pageRange(group) }) : t("voiceSplit.noPages")}
                  <span aria-hidden="true">·</span>
                  <span className="truncate">{t(`voiceSplit.status.${status}`)}</span>
                  {doubles.has(group) && <span className="shrink-0 font-medium text-amber-700 dark:text-amber-400">· {t("voiceSplit.double")}</span>}
                </span>
              </span>
              {group.copy && <Copy className="ml-auto size-3.5 shrink-0" aria-hidden="true" />}
            </button>
          );
        })}
      </div>
    </nav>
  );
}
