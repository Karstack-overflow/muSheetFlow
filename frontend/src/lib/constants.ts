const KEYS = ["C", "Bb", "Eb", "F"];
const VOICES = ["1", "2", "3", "4", "5", "6", "7", "8"];
const CLEFS = {
  Deutsch: ["Violinschlüssel", "Bassschlüssel", "Altschlüssel", "Tenorschlüssel", "Schlagzeugschlüssel"],
  English: ["Treble Clef", "Bass Clef", "Alto Clef", "Tenor Clef", "Percussion Clef"],
};

export const PART_ASSIGNMENT_FIELDS = ["instrument", "voice", "key", "clef"] as const;

export function partAssignmentOptions(instrumentNames: string[], targetLanguage: string) {
  return {
    instrument: instrumentNames,
    voice: VOICES,
    key: KEYS,
    clef: CLEFS[targetLanguage === "English" ? "English" : "Deutsch"],
  };
}

export const LANGUAGES = [
  { code: "en", label: "EN" },
  { code: "de", label: "DE" },
] as const;

export const OUTPUT_FORMATS = [
  { label: "export.a4Portrait", value: "A4 Portrait" },
  { label: "export.a4Landscape", value: "A4 Landscape" },
  { label: "export.asCropped", value: "As Cropped" },
] as const;
