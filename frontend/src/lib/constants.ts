import type { PartOptions, VoiceAssignment } from "./types";

export const APP_NAME = "muSheetFlow";

const VOICES = ["1", "2", "3", "4", "5", "6", "7", "8"];

export const PART_ASSIGNMENT_FIELDS = ["instrument", "voice", "key", "clef"] as const;
export const EMPTY_ASSIGNMENT: VoiceAssignment = { instrument: "", voice: "", key: "", clef: "" };

export function partAssignmentOptions(
  instrumentNames: string[], { keys, clefs }: PartOptions, targetLanguage: string,
) {
  return {
    instrument: instrumentNames,
    voice: VOICES,
    key: keys,
    clef: clefs.map((clef) => clef[targetLanguage === "English" ? "English" : "Deutsch"]),
  };
}

export const LANGUAGES = [
  { code: "en", label: "EN" },
  { code: "de", label: "DE" },
] as const;

export const OUTPUT_FORMATS = [
  { label: "export.automatic", value: "Automatic" },
  { label: "export.a4", value: "A4" },
  { label: "export.a5", value: "A5" },
  { label: "export.a4Portrait", value: "A4 Portrait" },
  { label: "export.a4Landscape", value: "A4 Landscape" },
  { label: "export.a5Portrait", value: "A5 Portrait" },
  { label: "export.a5Landscape", value: "A5 Landscape" },
  { label: "export.asCropped", value: "As cropped" },
] as const;
