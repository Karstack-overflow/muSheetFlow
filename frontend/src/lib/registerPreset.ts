// Register folders of a wind band, numbered in score order as many band libraries file them.
// Each instrument is listed under its German and English name, so the preset fits jobs
// analyzed in either language.
const WIND_BAND: { de: string; en: string; instruments: string[] }[] = [
  { de: "0 Partitur", en: "0 Full Score", instruments: ["Partitur", "Full Score"] },
  {
    de: "1 Flöte-Oboe", en: "1 Flute-Oboe",
    instruments: ["Piccolo", "Flöte", "Flute", "Oboe", "Flöte + Piccolo", "Flute + Piccolo"],
  },
  {
    de: "2 Klarinette", en: "2 Clarinet",
    instruments: ["Klarinette", "Clarinet", "Altklarinette", "Alto Clarinet", "Bassklarinette", "Bass Clarinet"],
  },
  {
    de: "3 Fagott-Saxophon", en: "3 Bassoon-Saxophone",
    instruments: [
      "Fagott", "Bassoon", "Sopransaxophon", "Soprano Saxophone", "Altsaxophon", "Alto Saxophone",
      "Tenorsaxophon", "Tenor Saxophone", "Baritonsaxophon", "Baritone Saxophone",
    ],
  },
  {
    de: "4 Trompete-Horn", en: "4 Trumpet-Horn",
    instruments: ["Flügelhorn", "Flugelhorn", "Kornett", "Cornet", "Trompete", "Trumpet", "Horn", "Althorn", "Alto Horn"],
  },
  {
    de: "5 Tiefes Blech", en: "5 Low Brass",
    instruments: [
      "Tenorhorn", "Bariton", "Baritone", "Euphonium", "Posaune", "Trombone",
      "Tenorhorn + Bariton", "Tenorhorn + Baritone", "Bassflügelhorn", "Bass Flugelhorn", "Basstrompete", "Bass Trumpet",
      "Bassposaune", "Bass Trombone", "Tuba",
    ],
  },
  {
    de: "6 Schlagzeug", en: "6 Percussion",
    instruments: [
      "Schlagzeug", "Drum Set", "Percussion", "Pauken", "Timpani", "Mallets", "Glockenspiel", "Chimes", "Lyra", "Bell Lyra",
      "Xylophon", "Xylophone", "Becken", "Cymbals", "Tamburin", "Tambourine",
      "Kleine Trommel", "Snare Drum", "Grosse Trommel", "Bass Drum",
    ],
  },
  {
    de: "7 Weitere Instrumente", en: "7 Additional Instruments",
    instruments: [
      "Kontrabass", "Double Bass", "E-Bass", "Electric Bass", "Gitarre", "Guitar", "Klavier", "Piano",
      "Keyboard", "Gesang", "Vocals", "Lead Sheet",
      "Stimme", "Part", "Begleitung", "Accompaniment",
    ],
  },
];

export function windBandPreset(language: string) {
  const german = language.startsWith("de");
  const registers = Object.fromEntries(WIND_BAND.flatMap((register) =>
    register.instruments.map((instrument) => [instrument, german ? register.de : register.en])));
  return { registers, default_register: german ? "Sonstige" : "Other" };
}
