import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Check, ChevronDown, ChevronLeft, ChevronRight, FileX, Merge, RotateCcw, Scissors, ZoomIn } from "lucide-react";
import type { partAssignmentOptions } from "@/lib/constants";
import type { VoiceAssignment } from "@/lib/types";
import { isExported, isOpenForReview, keptPages, pageRange, type ReviewGroup } from "@/lib/voiceReview";
import { cn } from "@/lib/utils";
import PartAssignmentFields from "../PartAssignmentFields";
import RememberTerm from "../RememberTerm";
import { NeutralBadge, SuccessBadge, WarningBadge } from "../StatusBadges";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Input } from "../ui/input";
import { Label } from "../ui/label";

type Page = ReviewGroup["pages"][number];

function GroupStatus({ group }: { group: ReviewGroup }) {
  const { t } = useTranslation();
  if (group.pages.length ? !isExported(group) : group.excluded) return <NeutralBadge>{t("voiceSplit.status.excluded")}</NeutralBadge>;
  if (isOpenForReview(group)) return <WarningBadge>{t("voiceSplit.status.open")}</WarningBadge>;
  return <SuccessBadge>{t(group.reviewed ? "voiceSplit.status.reviewed" : "voiceSplit.status.ready")}</SuccessBadge>;
}

function PageTile({ page, onPreview, onSkip, onSplit, onMove, canMoveBack, canMoveOn }: {
  page: Page;
  onPreview: () => void;
  onSkip: () => void;
  onSplit?: () => void;
  onMove: (direction: -1 | 1) => void;
  canMoveBack: boolean;
  canMoveOn: boolean;
}) {
  const { t } = useTranslation();
  const number = page.page + 1;
  return (
    <div className="w-36">
      <button type="button" onClick={onPreview} aria-label={t("voiceSplit.enlargePage", { n: number })}
        className="group/page relative block h-48 w-full overflow-hidden rounded-md border bg-white outline-none hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50">
        {page.thumbnail
          ? <img src={page.thumbnail} alt="" className={cn("size-full object-contain", page.skipped && "opacity-25")} />
          : <span className="flex size-full items-center justify-center text-2xl text-neutral-400">{number}</span>}
        {page.skipped && (
          <span className="absolute inset-x-0 top-1/2 -translate-y-1/2 bg-neutral-700 py-1 text-center text-xs font-medium text-white">
            {t("voiceSplit.skipped")}
          </span>
        )}
        <span className="absolute right-1 bottom-1 rounded-md bg-primary p-1 text-primary-foreground opacity-0 transition-opacity group-hover/page:opacity-100 group-focus-visible/page:opacity-100">
          <ZoomIn className="size-4" aria-hidden="true" />
        </span>
      </button>
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="icon-sm" disabled={!canMoveBack} onClick={() => onMove(-1)}
          aria-label={t("voiceSplit.moveLeft")} title={t("voiceSplit.moveLeft")}>
          <ChevronLeft />
        </Button>
        <span className="text-xs text-muted-foreground tabular-nums">{t("voiceSplit.page", { n: number })}</span>
        <Button variant="ghost" size="icon-sm" disabled={!canMoveOn} onClick={() => onMove(1)}
          aria-label={t("voiceSplit.moveRight")} title={t("voiceSplit.moveRight")}>
          <ChevronRight />
        </Button>
      </div>
      {onSplit && (
        <Button variant="ghost" size="xs" className="w-full" onClick={onSplit}
          aria-label={t("voiceSplit.splitFromPage", { n: number })}>
          <Scissors /> {t("voiceSplit.splitHere")}
        </Button>
      )}
      <Button variant="ghost" size="xs" className="w-full" onClick={onSkip}
        aria-label={t(page.skipped ? "voiceSplit.keepPageNumber" : "voiceSplit.skipPageNumber", { n: number })}>
        {page.skipped ? <RotateCcw /> : <FileX />}
        {t(page.skipped ? "voiceSplit.keepPage" : "voiceSplit.skipPage")}
      </Button>
      {page.inferred && !page.skipped && (
        <p className="text-center text-xs text-amber-700 dark:text-amber-400">{t("voiceSplit.inferredPage")}</p>
      )}
    </div>
  );
}

/** One part found in the score. It opens by itself while there is something to check. */
export default function VoiceGroupCard({
  group, options, targetLanguage, copyActions, joinActions, showAll, canMoveBack, canMoveOn,
  onRename, onAssign, onUpdate, onRemove, onPreview, onSkipPage, onSplit, onMovePage,
}: {
  group: ReviewGroup;
  options: ReturnType<typeof partAssignmentOptions>;
  targetLanguage: string;
  copyActions?: ReactNode;
  joinActions: ReactNode[];
  showAll: boolean;
  canMoveBack: boolean;
  canMoveOn: boolean;
  onRename: (name: string) => void;
  onAssign: (field: keyof VoiceAssignment, value: string) => void;
  onUpdate: (changes: Partial<ReviewGroup>) => void;
  onRemove: () => void;
  onPreview: (page: Page) => void;
  onSkipPage: (pageIndex: number) => void;
  onSplit?: (pageIndex: number) => void;
  onMovePage: (pageIndex: number, direction: -1 | 1) => void;
}) {
  const { t } = useTranslation();
  const [toggled, setToggled] = useState<boolean>();
  const open = isOpenForReview(group);
  const expanded = toggled ?? (open || showAll);
  const { instrument } = group.assignment;
  const unresolved = !group.excluded && !instrument.trim();
  const skipped = group.pages.length - keptPages(group).length;
  const flagged = group.review || !!group.reviewReasons?.length;
  const hints = [
    ...(unresolved ? [t("voiceSplit.unconfirmed")] : []),
    ...(group.reviewReasons ?? []).map((reason) => t(`voiceSplit.reasons.${reason}`)),
    ...(group.review && !group.reviewReasons?.length ? [t("voiceSplit.needsReview")] : []),
  ];

  return (
    <section aria-label={group.name} data-open={open || undefined}
      className={cn("scroll-mt-20 space-y-3 rounded-xl border bg-card px-4 py-2", group.excluded && "bg-muted/40",
        expanded && "pb-4", open && "border-amber-500/50")}>
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" aria-expanded={expanded} onClick={() => setToggled(!expanded)}
          className="-ml-2 flex min-w-48 flex-1 flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-1 py-1 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50">
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", expanded && "rotate-180")} aria-hidden="true" />
          <h3 className={cn("text-base font-semibold", group.excluded && "text-muted-foreground")}>
            {group.kind === "blank" ? t("voiceSplit.kinds.blank") : group.name || t("voiceSplit.groupNamePlaceholder")}
          </h3>
          <GroupStatus group={group} />
          <span className="text-sm text-muted-foreground">
            {group.kind && !["part", "blank"].includes(group.kind) && `${t(`voiceSplit.kinds.${group.kind}`)} · `}
            {group.pages.length > 0
              ? t("voiceSplit.pages", { count: group.pages.length, range: pageRange(group) })
              : t("voiceSplit.noPages")}
            {skipped > 0 && ` · ${t("voiceSplit.skippedCount", { count: skipped })}`}
          </span>
        </button>
        <div className="flex items-center gap-2">
          <Label className="text-sm font-normal">
            <Checkbox checked={!group.excluded}
              onCheckedChange={(checked) => onUpdate({ excluded: checked !== true })} />
            {t("voiceSplit.includeGroup")}
          </Label>
          <Button variant="ghost" size="icon-sm" onClick={onRemove}
            aria-label={t("voiceSplit.removeGroup")} title={t("voiceSplit.removeGroup")}>
            <Merge />
          </Button>
        </div>
      </header>

      {expanded && <>
      <div className="grid gap-2 lg:grid-cols-[3fr_1fr]">
        <PartAssignmentFields value={group.assignment} options={options}
          onChange={(field, value) => {
            setToggled(true); // Stays open while it is corrected, even if nothing is left to check.
            onAssign(field, value);
          }}
          className="grid-cols-2 sm:grid-cols-[2fr_1fr_1fr_1.5fr]" />
        <div className="min-w-0 space-y-1">
          <span className="text-xs text-muted-foreground" aria-hidden="true">{t("voiceSplit.pdfName")}</span>
          <Input aria-label={t("voiceSplit.pdfName")} value={group.name} onChange={(event) => onRename(event.target.value)}
            placeholder={t("voiceSplit.groupNamePlaceholder")} />
        </div>
      </div>

      {instrument !== group.detectedInstrument && options.instrument.includes(instrument) && (
        <RememberTerm key={group.pages[0]?.page} hint={group.labelHint ?? ""}
          language={targetLanguage} instrument={instrument} />
      )}

      {hints.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-muted/60 px-3 py-2 text-sm">
          <ul className="space-y-0.5">{hints.map((hint) => <li key={hint}>{hint}</li>)}</ul>
          {flagged && !group.excluded && (
            <Button variant="outline" size="sm" disabled={unresolved}
              onClick={() => {
                setToggled(undefined);
                onUpdate({ reviewed: !group.reviewed });
              }}>
              {group.reviewed ? <RotateCcw /> : <Check />}
              {t(group.reviewed ? "voiceSplit.reopenReview" : "voiceSplit.markReviewed")}
            </Button>
          )}
        </div>
      )}
      {copyActions}
      {joinActions.length > 0 && <div className="flex flex-wrap gap-2">{joinActions}</div>}

      <div className="flex flex-wrap gap-3">
        {group.pages.map((page, index) => (
          <PageTile key={page.page} page={page} onPreview={() => onPreview(page)}
            onSkip={() => onSkipPage(index)}
            onSplit={onSplit && index > 0 ? () => onSplit(index) : undefined}
            canMoveBack={canMoveBack} canMoveOn={canMoveOn}
            onMove={(direction) => onMovePage(index, direction)} />
        ))}
      </div>
      </>}
    </section>
  );
}
