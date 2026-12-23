import { useTranslation } from "react-i18next";
import { Check } from "lucide-react";
import type { WorkDetails } from "@/lib/types";
import { SuccessBadge } from "../StatusBadges";
import { Input } from "../ui/input";
import { Label } from "../ui/label";

const FIELDS = [
  { name: "title", label: "scoreExport.title", maxLength: 500 },
  { name: "composer", label: "scoreExport.composer", maxLength: 500 },
  { name: "arranger", label: "scoreExport.arranger", maxLength: 500 },
  { name: "publisher", label: "scoreExport.publisher", maxLength: 500 },
  { name: "archive_id", label: "scoreExport.archiveId", maxLength: 120 },
] as const;

/** Title, composer and the like, saved with the project. Always open, so that nobody forgets them. */
export default function WorkDetailsCard({ project, details, onChange }: {
  project: string;
  details: WorkDetails;
  onChange: (changes: WorkDetails) => void;
}) {
  const { t } = useTranslation();
  const entered = (name: keyof WorkDetails) => !!details[name]?.trim();
  // Without a title the project name is used, and an archive number is optional.
  const missing = FIELDS.filter(({ name }) => name !== "title" && name !== "archive_id" && !entered(name));
  return (
    <section aria-labelledby="work-details" className="space-y-3 rounded-xl border px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <h2 id="work-details" className="font-medium">{t("workDetails.heading")}</h2>
        {missing.length > 0 ? (
          <span className="text-amber-700 dark:text-amber-400">
            {t("workDetails.missing", { fields: missing.map(({ label }) => t(label)).join(", ") })}
          </span>
        ) : <SuccessBadge>{t("workDetails.complete")}</SuccessBadge>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {FIELDS.map(({ name, label, maxLength }) => (
          <Label key={name} className="grid content-start gap-1">
            <span className="flex items-center gap-1">
              {t(label)}
              {entered(name) && <Check className="size-3.5 text-green-700 dark:text-green-400" aria-hidden="true" />}
            </span>
            <Input value={details[name] ?? ""} maxLength={maxLength} placeholder={name === "title" ? project : undefined}
              onChange={(event) => onChange({ [name]: event.target.value })} />
          </Label>
        ))}
      </div>
      <p className="text-xs text-muted-foreground">{t("workDetails.hint")}</p>
    </section>
  );
}
