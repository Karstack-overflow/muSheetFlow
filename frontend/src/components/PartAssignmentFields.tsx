import { useTranslation } from "react-i18next";
import { PART_ASSIGNMENT_FIELDS, type partAssignmentOptions } from "@/lib/constants";
import type { VoiceAssignment } from "@/lib/types";
import { cn } from "@/lib/utils";
import { isUnknown } from "@/lib/voiceReview";
import PartAssignmentInput from "./PartAssignmentInput";

/** Instrument, part, transposition and clef, as both reviews show them. */
export default function PartAssignmentFields({ value, options, onChange, className }: {
  value: Partial<VoiceAssignment>;
  options: ReturnType<typeof partAssignmentOptions>;
  onChange: (field: keyof VoiceAssignment, value: string) => void;
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <div className={cn("grid gap-2", className)}>
      {PART_ASSIGNMENT_FIELDS.map((field) => {
        const label = t(`voiceSplit.fields.${field}`);
        return (
          <div key={field} className="min-w-0 space-y-1">
            <span className="text-xs text-muted-foreground" aria-hidden="true">{label}</span>
            <PartAssignmentInput label={label} value={isUnknown(value[field]) ? "" : value[field] ?? ""} options={options[field]}
              onChange={(next) => onChange(field, next)} />
          </div>
        );
      })}
    </div>
  );
}
