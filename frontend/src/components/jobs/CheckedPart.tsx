import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ChevronDown, Eye } from "lucide-react";
import type { JobResult } from "@/lib/types";
import { assignmentName, hasInstrument, needsReview } from "@/lib/voiceReview";
import { cn } from "@/lib/utils";
import { NeutralBadge, SuccessBadge, WarningBadge } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

/** A part that needs no attention, as one line. Its card opens below for corrections. */
export default function CheckedPart({ part, expanded, onToggle, onInclude, onPreview, children }: {
  part: JobResult;
  expanded: boolean;
  onToggle: () => void;
  onInclude: (include: boolean) => void;
  onPreview: () => void;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const name = hasInstrument(part) ? assignmentName(part) : t("review.unknown");
  return (
    <li className="px-2 py-1">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button type="button" aria-expanded={expanded} onClick={onToggle}
          className="flex min-w-48 flex-1 items-center gap-2 rounded-md px-1 py-1.5 text-left text-sm outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50">
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", expanded && "rotate-180")} aria-hidden="true" />
          <span className="font-medium">{name}</span>
          <span className="truncate text-muted-foreground">
            {[part.clef, part.page_count && t("review.pageCount", { count: part.page_count })].filter(Boolean).join(" · ")}
          </span>
        </button>
        {part.excluded ? <NeutralBadge>{t("review.excluded")}</NeutralBadge>
          : needsReview(part) ? <WarningBadge>{t("review.check")}</WarningBadge>
            : <SuccessBadge>{t("review.checked")}</SuccessBadge>}
        <Label className="font-normal">
          <Checkbox checked={!part.excluded} onCheckedChange={(checked) => onInclude(checked === true)} />
          {t("review.include")}
        </Label>
        <Button variant="ghost" size="icon" onClick={onPreview}
          aria-label={t("review.enlarge", { name })} title={t("review.enlarge", { name })}>
          <Eye />
        </Button>
      </div>
      {expanded && <div className="max-w-md py-2">{children}</div>}
    </li>
  );
}
