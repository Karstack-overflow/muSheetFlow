// Export templates and register mapping: stored on the server, and as a file for backups
// or another installation.
export type ExportSettings = {
  filename_template: string;
  folder_template: string;
  default_register: string;
  /** Instrument name to register folder. */
  registers: Record<string, string>;
};

const TYPE = "musheetflow-export-settings";
const TEXT_FIELDS = ["filename_template", "folder_template", "default_register"] as const;

export function settingsFile({ filename_template, folder_template, default_register, registers }: ExportSettings) {
  const data = { type: TYPE, version: 1, filename_template, folder_template, default_register, registers };
  return new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" });
}

/** Read stored settings; returns null when they are incomplete or invalid. */
export function fromStoredSettings(data: unknown): ExportSettings | null {
  if (typeof data !== "object" || data === null) return null;
  const record = data as Record<string, unknown>;
  if (TEXT_FIELDS.some((field) => typeof record[field] !== "string")) return null;
  const registers = record.registers;
  if (typeof registers !== "object" || registers === null || Array.isArray(registers)) return null;
  const entries = Object.entries(registers as Record<string, unknown>);
  if (entries.some(([instrument, register]) =>
    typeof register !== "string" || !instrument.trim() || !register.trim()
    || instrument.includes("=") || register.includes("=") || /[\r\n]/.test(instrument + register))) {
    return null;
  }
  return {
    filename_template: record.filename_template as string,
    folder_template: record.folder_template as string,
    default_register: record.default_register as string,
    registers: registers as Record<string, string>,
  };
}

/** Read a settings file; returns null when it is no muSheetFlow export settings file. */
export function readSettingsFile(text: string): ExportSettings | null {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return null;
  }
  if (typeof data !== "object" || data === null) return null;
  const record = data as Record<string, unknown>;
  if (record.type !== TYPE || record.version !== 1) return null;
  return fromStoredSettings(record);
}
