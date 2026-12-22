import { useMemo } from "react";
import { queryOptions, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api } from "./api";
import { fromStoredSettings, type ExportSettings } from "./exportSettingsFile";
import { windBandPreset } from "./registerPreset";

// Settings of versions that kept them in the browser; read until settings are saved on the server.
const storageKey = "musheetflow.export-templates";

function defaultSettings(language: string): ExportSettings {
  const defaults: ExportSettings = {
    filename_template: "{title} - {instrument} {voice}.pdf",
    folder_template: "{register}",
    ...windBandPreset(language),
  };
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? "{}");
    for (const key of ["filename_template", "folder_template"] as const) {
      if (typeof saved?.[key] === "string") defaults[key] = saved[key];
    }
    // Settings saved without any register mapping get the wind band preset.
    if (saved?.registerLines?.trim()) {
      const lines = (saved.registerLines as string).split("\n").map((line) => line.split("=").map((part) => part.trim()));
      defaults.registers = Object.fromEntries(lines.filter((line) => line.length === 2 && line[0] && line[1]));
      if (typeof saved.default_register === "string") defaults.default_register = saved.default_register;
    }
  } catch {
    // Settings still work when browser storage is unavailable.
  }
  return defaults;
}

// On the server, so every browser and device uses the same ones.
export const exportSettingsQueryOptions = () =>
  queryOptions({
    queryKey: ["export-settings"],
    queryFn: async () => (await api.get<ExportSettings | null>("/export-settings")).data,
  });

/** What the server has stored, or the defaults while nothing is saved. */
export const resolveExportSettings = (stored: unknown, language: string) =>
  fromStoredSettings(stored) ?? defaultSettings(language);

/** The saved folders and templates, or the defaults while nothing is saved. */
export function useExportSettings() {
  const { i18n } = useTranslation();
  const { data, isError } = useQuery(exportSettingsQueryOptions());
  const settings = useMemo(
    () => (data === undefined ? undefined : resolveExportSettings(data, i18n.language)),
    [data, i18n.language],
  );
  return { settings, isError };
}
