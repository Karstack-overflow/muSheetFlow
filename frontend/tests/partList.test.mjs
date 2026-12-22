import assert from "node:assert/strict";
import test from "node:test";
import { partListCsv } from "../src/lib/partList.ts";

const part = (fields) => ({ instrument: "Posaune", voice: "1", key: "", clef: "Bassschlüssel", page_count: 3,
  original_filename: "Marsch_Posaune 1.pdf", ...fields });

test("lists clefs and the ZIP selection in columns a German spreadsheet reads", () => {
  const csv = partListCsv([part(), part({ voice: "2", clef: undefined, excluded: true })],
    ["Instrument", "Stimme", "Stimmung", "Schlüssel", "Seiten", "Im ZIP", "Datei"], "ja", "nein");
  assert.equal(csv, "\uFEFFInstrument;Stimme;Stimmung;Schlüssel;Seiten;Im ZIP;Datei\r\n" +
    "Posaune;1;;Bassschlüssel;3;ja;Marsch_Posaune 1.pdf\r\n" +
    "Posaune;2;;;3;nein;Marsch_Posaune 1.pdf\r\n");
});

test("quotes separators and never writes a formula", () => {
  const csv = partListCsv([part({ instrument: '=HYPERLINK("x")', original_filename: "a;b.pdf" })], [], "ja", "nein");
  assert.match(csv, /"'=HYPERLINK\(""x""\)";1/);
  assert.match(csv, /;"a;b.pdf"/);
});
