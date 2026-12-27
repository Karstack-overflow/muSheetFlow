import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import type { Job } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "./ui/badge";

const TONES = {
  success: "bg-green-600/10 text-green-700 dark:bg-green-400/10 dark:text-green-400",
  warning: "bg-amber-600/10 text-amber-700 dark:bg-amber-400/10 dark:text-amber-400",
  error: "bg-destructive/10 text-destructive",
  busy: "bg-blue-600/10 text-blue-700 dark:bg-blue-400/10 dark:text-blue-300",
};

function ToneBadge({ tone, title, children }: { tone: keyof typeof TONES; title?: string; children: ReactNode }) {
  return (
    <Badge className={cn("border-none tabular-nums", TONES[tone])} title={title}>
      {tone === "busy" ? <Loader2 className="animate-spin" />
        : <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />}
      {children}
    </Badge>
  );
}

export const SuccessBadge = ({ children }: { children: ReactNode }) => <ToneBadge tone="success">{children}</ToneBadge>;
export const WarningBadge = ({ children }: { children: ReactNode }) => <ToneBadge tone="warning">{children}</ToneBadge>;
export const NeutralBadge = ({ children }: { children: ReactNode }) => (
  <Badge variant="secondary" className="text-muted-foreground">{children}</Badge>
);

/** How far the finished parts of a project are. */
export function JobStatus({ job }: { job: Job }) {
  const { t } = useTranslation();
  switch (job.status) {
    case "pending":
    case "processing":
      return <ToneBadge tone="busy">{t("status.processing")}{!!job.total && ` ${job.progress}/${job.total}`}</ToneBadge>;
    case "completed":
      if (job.zip_outdated) return <WarningBadge>{t("status.zipOutdated")}</WarningBadge>;
      return <SuccessBadge>{t("status.completed")}</SuccessBadge>;
    case "failed":
      return <ToneBadge tone="error" title={job.error}>{t("status.failed")}</ToneBadge>;
    default:
      return <WarningBadge>{t("status.waitingAssignment")}</WarningBadge>;
  }
}

/** For example "20 pages · 17 parts · 2 further copies". */
export function ReviewSummary({ pages, parts, copies }: { pages: number; parts: number; copies: number }) {
  const { t } = useTranslation();
  return (
    <span className="text-sm">
      {[pages > 0 && t("review.pageCount", { count: pages }), t("review.partCount", { count: parts }),
        copies > 0 && t("review.copyCount", { count: copies })].filter(Boolean).join(" · ")}
    </span>
  );
}
