import { useTranslation } from "react-i18next";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./ui/button";

export default function PageNavigation({ page, total, onChange }: {
  page: number;
  total: number;
  onChange: (page: number) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="flex items-center gap-2">
      <Button variant="outline" size="icon" disabled={page === 0} onClick={() => onChange(page - 1)}
        aria-label={t("review.previousPage")} title={t("review.previousPage")}>
        <ChevronLeft />
      </Button>
      <span className="text-sm tabular-nums" aria-live="polite">{t("review.pageOf", { page: page + 1, total })}</span>
      <Button variant="outline" size="icon" disabled={page === total - 1} onClick={() => onChange(page + 1)}
        aria-label={t("review.nextPage")} title={t("review.nextPage")}>
        <ChevronRight />
      </Button>
    </div>
  );
}
