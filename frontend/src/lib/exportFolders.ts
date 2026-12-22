import type { ExportSettings } from "./exportSettingsFile";
import type { Mapping } from "./types";

type Registers = ExportSettings["registers"];

/** One instrument with its names in both languages, or a name only the folder settings know. */
export type InstrumentNames = string[];

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
const byNumber = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });

/** The folder of an instrument, by whichever of its names has one. */
export function folderOf(registers: Registers, names: InstrumentNames) {
  for (const name of names) {
    const entry = Object.entries(registers).find(([instrument]) => same(instrument, name));
    if (entry) return entry[1];
  }
  return "";
}

/** Put all names of an instrument into one folder. Without a folder it goes to the default one. */
export function setFolder(registers: Registers, names: InstrumentNames, folder: string): Registers {
  const others = Object.entries(registers).filter(([instrument]) => !names.some((name) => same(name, instrument)));
  return Object.fromEntries([...others, ...(folder.trim() ? names.map((name) => [name, folder]) : [])]);
}

/** Every instrument once, the name in the wanted language first. */
export function instrumentNames(mappings: Mapping[], registers: Registers, language: "Deutsch" | "English"): InstrumentNames[] {
  const rows: InstrumentNames[] = [];
  const known = (name: string) => rows.some((row) => row.some((other) => same(other, name)));
  for (const mapping of mappings) {
    const names = [mapping[language], language === "Deutsch" ? mapping.English : mapping.Deutsch]
      .map((name) => (name ?? "").trim());
    const fresh = names.filter((name, i) => name && !known(name) && !(i && same(name, names[0])));
    if (fresh.length) rows.push(fresh);
  }
  for (const name of Object.keys(registers)) if (!known(name)) rows.push([name.trim()]);
  return rows;
}

/** An instrument whose other name has no folder yet, for example after a rename, gets the same folder. */
export function completeRegisters(registers: Registers, mappings: Mapping[]): Registers {
  // Spaces left from typing would make a second folder of the same name.
  const spaced = Object.values(registers).some((folder) => folder !== folder.trim());
  let complete = spaced
    ? Object.fromEntries(Object.entries(registers).map(([name, folder]) => [name, folder.trim()]))
    : registers;
  for (const names of instrumentNames(mappings, registers, "Deutsch")) {
    const folder = folderOf(complete, names);
    const missing = folder ? names.filter((name) => !folderOf(registers, [name])) : [];
    if (missing.length) complete = setFolder(complete, missing, folder);
  }
  return complete;
}

export function folderNames(registers: Registers) {
  return [...new Set(Object.values(registers).filter((folder) => folder.trim()))].sort(byNumber);
}

export function renameFolder(registers: Registers, from: string, to: string): Registers {
  if (!to.trim()) return registers;
  return Object.fromEntries(Object.entries(registers).map(([name, folder]) => [name, folder === from ? to.trim() : folder]));
}

/** Instruments without a folder first, then in the order of the folders. */
export function sortByFolder(rows: InstrumentNames[], registers: Registers) {
  return [...rows].sort((a, b) =>
    byNumber(folderOf(registers, a), folderOf(registers, b)) || byNumber(a[0], b[0]));
}
