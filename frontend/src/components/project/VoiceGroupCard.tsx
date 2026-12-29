import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Info, Merge, RotateCcw } from "lucide-react";
import type { partAssignmentOptions } from "@/lib/constants";
import type { VoiceAssignment } from "@/lib/types";
import { hasInstrument, isExported, isOpenForReview, pageRange, type ReviewGroup } from "@/lib/voiceReview";
import { partTitle } from "./VoiceQueue";
import ReviewPages from "./ReviewPages";
import PartAssignmentFields from "../PartAssignmentFields";
import RememberTerm from "../RememberTerm";
import { NeutralBadge, SuccessBadge, WarningBadge } from "../StatusBadges";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Input } from "../ui/input";
import { Label } from "../ui/label";

function GroupStatus({ group }: { group: ReviewGroup }) {
  const { t } = useTranslation();
  if (group.pages.length ? !isExported(group) : group.excluded) return <NeutralBadge>{t("voiceSplit.status.excluded")}</NeutralBadge>;
  if (isOpenForReview(group)) return <WarningBadge>{t("voiceSplit.status.open")}</WarningBadge>;
  return <SuccessBadge>{t(group.reviewed ? "voiceSplit.status.reviewed" : "voiceSplit.status.ready")}</SuccessBadge>;
}

export default function VoiceGroupCard({
  group, sameNamed, options, targetLanguage, copyActions, joinActions, urls, index, onSelect, onRename, onAssign, onUpdate, onRemove, ...pageActions
}: {
  group: ReviewGroup;
  sameNamed?: ReviewGroup[];
  options: ReturnType<typeof partAssignmentOptions>;
  targetLanguage: string;
  copyActions?: ReactNode;
  joinActions: ReactNode[];
  urls: string[];
  index: number;
  onSelect: (index: number) => void;
  canMoveBack: boolean;
  canMoveOn: boolean;
  onRename: (name: string) => void;
  onAssign: (field: keyof VoiceAssignment, value: string) => void;
  onUpdate: (changes: Partial<ReviewGroup>) => void;
  onRemove: () => void;
  onPreview: (pageIndex: number) => void;
  onSkipPage: (pageIndex: number) => void;
  onSplit?: (pageIndex: number) => void;
  onMovePage: (pageIndex: number, direction: -1 | 1) => void;
}) {
  const { t } = useTranslation();
  const { instrument } = group.assignment;
  const unresolved = !group.excluded && !hasInstrument(group.assignment);
  const hints = [
    ...(unresolved ? [t("voiceSplit.unconfirmed")] : []),
    ...(group.reviewReasons ?? []).map((reason) => t(`voiceSplit.reasons.${reason}`)),
    ...(group.review && !group.reviewReasons?.length ? [t("voiceSplit.needsReview")] : []),
  ];

  return (
    <section aria-label={group.name} className="@container min-w-0 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2">
        <h3 className="text-base font-semibold wrap-anywhere" aria-live="polite">{partTitle(group, t)}</h3>
        <GroupStatus group={group} />
        {group.kind && !["part", "blank", "unknown"].includes(group.kind) &&
          <span className="text-muted-foreground">{t(`voiceSplit.kinds.${group.kind}`)}</span>}
        <div className="ml-auto flex items-center gap-2">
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

      <ReviewPages pages={group.pages} urls={urls} index={index} onSelect={onSelect} {...pageActions} />
      <div className="space-y-3 p-3">
        <div className="grid gap-2 @3xl:grid-cols-[3fr_1fr]">
          <PartAssignmentFields value={group.assignment} options={options} onChange={onAssign}
            className="grid-cols-2 @max-lg:[&>div:first-child]:col-span-2 @max-lg:[&>div:last-child]:col-span-2 @lg:grid-cols-[2fr_1fr_1fr_1.5fr]" />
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
        {!!sameNamed?.length && (
          <p role="status" className="rounded-lg border border-amber-500 px-3 py-2 text-sm">
            {t("voiceSplit.sameName", { pages: sameNamed.map(pageRange).join(", ") })}
          </p>
        )}
        {isOpenForReview(group) && hints.length > 0 && (
          <div className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">
            <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <ul>{hints.map((hint) => <li key={hint}>{hint}</li>)}</ul>
          </div>
        )}
        {group.reviewed && isExported(group) && !unresolved && (
          <Button variant="ghost" size="sm" onClick={() => onUpdate({ reviewed: false, review: true })}>
            <RotateCcw /> {t("voiceSplit.reopenReview")}
          </Button>
        )}
        {copyActions}
        {joinActions.length > 0 && <div className="flex flex-wrap gap-2">{joinActions}</div>}
      </div>
    </section>
  );
}
