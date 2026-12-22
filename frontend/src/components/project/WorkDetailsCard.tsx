import { useTranslation } from "react-i18next";
import { ChevronDown } from "lucide-react";
import type { WorkDetails } from "@/lib/types";
import { Input } from "../ui/input";
import { Label } from "../ui/label";

const FIELDS = [
  { name: "title", label: "scoreExport.title", maxLength: 500 },
  { name: "composer", label: "scoreExport.composer", maxLength: 500 },
  { name: "arranger", label: "scoreExport.arranger", maxLength: 500 },
  { name: "publisher", label: "scoreExport.publisher", maxLength: 500 },
  { name: "archive_id", label: "scoreExport.archiveId", maxLength: 120 },
] as const;

/** Title, composer and the like, entered at any time and saved with the project. */
export default function WorkDetailsCard({ project, details, onChange }: {
  project: string;
  details: WorkDetails;
  onChange: (changes: WorkDetails) => void;
}) {
  const { t } = useTranslation();
  const summary = FIELDS.map(({ name }) => details[name]?.trim()).filter(Boolean).join(" · ");
  return (
    <details className="group rounded-xl border px-4 py-3">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-medium">
        <ChevronDown className="size-4 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
        <span className="shrink-0">{t("workDetails.heading")}</span>
        <span className="truncate font-normal text-muted-foreground group-open:hidden">
          {summary || t("workDetails.empty")}
        </span>
      </summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {FIELDS.map(({ name, label, maxLength }) => (
          <Label key={name} className="grid gap-1">
            {t(label)}
            <Input value={details[name] ?? ""} maxLength={maxLength} placeholder={name === "title" ? project : undefined}
              onChange={(event) => onChange({ [name]: event.target.value })} />
          </Label>
        ))}
      </div>
      <p className="mt-3 text-xs text-muted-foreground">{t("workDetails.hint")}</p>
    </details>
  );
}
