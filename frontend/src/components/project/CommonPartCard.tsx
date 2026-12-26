import { useTranslation } from "react-i18next";
import { EMPTY_ASSIGNMENT } from "@/lib/constants";
import type { ProjectSettings, VoiceAssignment } from "@/lib/types";
import PartAssignmentFields from "../PartAssignmentFields";
import { useAssignmentOptions } from "./useAssignmentOptions";

/** Instrument and part of all PDFs, entered once. The review changes it for single PDFs. */
export default function CommonPartCard({ settings, onChange }: {
  settings: ProjectSettings;
  onChange: (part: VoiceAssignment) => void;
}) {
  const { t } = useTranslation();
  const options = useAssignmentOptions(settings.target_language);
  const part = { ...EMPTY_ASSIGNMENT, ...settings.part };
  return (
    <section aria-labelledby="common-part" className="space-y-3 rounded-xl border px-4 py-3">
      <h2 id="common-part" className="text-sm font-medium">{t("pieces.commonPart")}</h2>
      <PartAssignmentFields value={part} options={options} className="max-w-3xl grid-cols-2 sm:grid-cols-[2fr_1fr_1fr_1.5fr]"
        onChange={(field, value) => onChange({ ...part, [field]: value })} />
      <p className="text-xs text-muted-foreground">{t("pieces.commonPartHint")}</p>
    </section>
  );
}
