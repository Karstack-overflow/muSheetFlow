import assert from "node:assert/strict";
import test from "node:test";
import { windBandPreset } from "../src/lib/registerPreset.ts";
import {
  completeRegisters, folderNames, folderOf, instrumentNames, renameFolder, setFolder, sortByFolder,
} from "../src/lib/exportFolders.ts";

const mappings = [
  { Term: "flöte", Deutsch: "Flöte", English: "Flute" },
  { Term: "oboe", Deutsch: "Oboe", English: "Oboe" },
  { Term: "querflöte", Deutsch: "Flöte", English: "Flute" },
  { Term: "horn", Deutsch: "Waldhorn", English: "Horn" },
];
const registers = { Flöte: "1 Holz", flute: "1 Holz", Oboe: "1 Holz", Horn: "10 Blech", Gesang: "2 Chor" };

test("each instrument is listed once, with names only the folders know at the end", () => {
  assert.deepEqual(instrumentNames(mappings, registers, "Deutsch"),
    [["Flöte", "Flute"], ["Oboe"], ["Waldhorn", "Horn"], ["Gesang"]]);
  assert.equal(instrumentNames(mappings, registers, "English")[0][0], "Flute");
});

test("a folder applies to both names and leaves the others alone", () => {
  const moved = setFolder(registers, ["Flöte", "Flute"], "0 Flöten");
  assert.deepEqual(moved, { Oboe: "1 Holz", Horn: "10 Blech", Gesang: "2 Chor", Flöte: "0 Flöten", Flute: "0 Flöten" });
  assert.equal(folderOf(setFolder(moved, ["Flöte", "Flute"], ""), ["Flöte", "Flute"]), "");
});

test("a renamed instrument keeps its folder in the ZIP", () => {
  assert.equal(completeRegisters(registers, mappings).Waldhorn, "10 Blech");
  assert.equal(completeRegisters(registers, mappings).Horn, "10 Blech");
  const complete = { Flöte: "1", Flute: "2" };
  assert.deepEqual(completeRegisters({ Oboe: "1 Holz " }, []), { Oboe: "1 Holz" });
  assert.equal(completeRegisters(complete, mappings.slice(0, 1)), complete);
});

test("folders are ordered by number and renamed for all their instruments", () => {
  assert.deepEqual(folderNames(registers), ["1 Holz", "2 Chor", "10 Blech"]);
  assert.deepEqual(folderNames(renameFolder(registers, "1 Holz", "2 Chor")), ["2 Chor", "10 Blech"]);
  assert.equal(renameFolder(registers, "1 Holz", " "), registers);
  assert.deepEqual(sortByFolder([["Horn"], ["Tuba"], ["Oboe"]], registers), [["Tuba"], ["Oboe"], ["Horn"]]);
});

test("combined parts and distinct low brass labels have default register folders", () => {
  const { registers } = windBandPreset("de");
  assert.equal(registers["Flöte + Piccolo"], "1 Flöte-Oboe");
  assert.equal(registers["Tenorhorn + Baritone"], "5 Tiefes Blech");
  assert.equal(registers.Basstrompete, "5 Tiefes Blech");
  assert.equal(registers["Bell Lyra"], "6 Schlagzeug");
});
