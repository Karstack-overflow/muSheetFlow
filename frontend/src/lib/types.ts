export type Job = {
  id: string
  project: string
  /** Missing in jobs of older versions. */
  created_at?: string
  detached?: boolean
  status: string
  progress: number
  total: number
  target_language: "Deutsch" | "English"
  error?: string
  result_file?: string
  zip_outdated?: boolean
  /** How the pages were drawn. Missing in jobs of older versions. */
  page_settings?: Record<string, unknown>
  /** Jobs of projects with one part and many pieces, and the state of the pieces their ZIP was made from. */
  workflow?: "pieces"
  state?: string
  /** PDFs with soiled pages that were cleaned. */
  stained?: string[]
}

export type Mapping = {
  Term: string
  Deutsch: string
  English: string
}

export interface JobResult {
  original_filename: string
  temp_file: string
  raw_ocr: string
  instrument: string
  voice: string
  key: string
  clef?: string
  assignment_source?: "confirmed" | "ocr" | "filename" | "folder" | "metadata" | "text" | "conflict"
  reviewed?: boolean
  page_count?: number
  archive?: string
  zip_path?: string
  label_text?: string
  evidence?: { origin: string; label: string }[]
  duplicate_of?: string
  excluded?: boolean
}

export type VoiceAssignment = {
  instrument: string
  voice: string
  key: string
  clef: string
}

/** "parts": one piece, split into its parts. "pieces": one part, individual pieces and books. */
export type Workflow = "parts" | "pieces"

export type Project = {
  name: string
  file_count: number
  part_count?: number
  review?: { filename: string; parts: number; open: number } | null
  workflow: Workflow
}

export type PieceField = "title" | "composer" | "arranger"

export type PieceDetail = {
  value: string
  status: "confirmed" | "sure" | "unsure" | "empty"
  /** Codes, translated under pieces.reasons. */
  reasons: string[]
  /** What another reading, the PDF metadata, the file name or a confirmed name says. */
  alternative: string
  suggested: string
}

export type Piece = Record<PieceField, PieceDetail> & {
  filename: string
  recognized: boolean
  export_name: string
  revision: string
  /** Page or number in the collection, such as "7", "10c" or "26-27". */
  number: string
  page_count: number | null
  /** Only if it differs from the part of all PDFs. */
  assignment: VoiceAssignment | null
}


/** A table of contents compared with the pieces of a project. */
export type PieceListMatch = {
  entries: { number: string; title: string; pieces: { filename: string; title: string }[] }[]
  unlisted: string[]
}

export type FileInfo = {
  filename: string
  // The part confirmed in the split review, and the PDF it was made from.
  assignment?: VoiceAssignment | null
  source?: string | null
  // Zero-based pages of that PDF.
  source_pages?: number[] | null
  page_count?: number | null
  split_source?: boolean
  prepared?: boolean
  // An unfinished split review is saved.
  draft?: boolean
  size: number
  created_at: string
}

export type VoiceGroup = {
  kind?: "part" | "score" | "cover" | "instrument_list" | "advertisement" | "blank" | "unknown"
  needs_review?: boolean
  review_reasons?: string[]
  inferred_pages?: number[]
  // Copies of one print: the first copy's group index, this copy's number and their count.
  copy?: { of: number; number: number; count: number } | null
  name: string
  instrument: string
  voice: string
  key: string
  // Clef read from the first staff ("Violinschlüssel", "Bassschlüssel"), empty when unclear.
  clef?: string
  pages: number[]
  raw_ocr: string[]
  thumbnails: string[]
  // Quarter turns counterclockwise that set each page upright.
  turns: number[]
}

export type VoiceAnalysisProgress = {
  phase: "book" | "open" | "render" | "headers" | "footers" | "group" | "clefs" | "copies";
  done: number;
  total: number;
}

export type VoiceAnalysis = {
  duplicate_candidates?: { groups: number[]; reason: string }[]
  groups: VoiceGroup[]
  page_count: number
  source_revision: string
}

export type VoiceReviewDraft = {
  source_revision: string
  page_count: number
  separate_sets: number[]
  groups: {
    name: string
    assignment: VoiceAssignment
    kind?: VoiceGroup["kind"]
    review?: boolean
    reviewReasons?: string[]
    labelHint?: string
    detectedInstrument?: string
    reviewed?: boolean
    copySet?: number
    copy?: { number: number; count: number }
    excluded?: boolean
    pages: { page: number; thumbnail?: string; inferred?: boolean; turn?: number; skipped?: boolean }[]
  }[]
}

/** Details of the work, entered in the project and used for every ZIP. Older projects lack them. */
export type WorkDetails = Partial<Record<"title" | "composer" | "arranger" | "publisher" | "archive_id", string>>

export type ProjectSettings = WorkDetails & {
  rotation: number
  do_split: boolean
  crop_x: number
  crop_y: number
  crop_w: number
  crop_h: number
  auto_deskew: boolean
  auto_enhance: boolean
  remove_white_pages: boolean
  auto_tight_crop: boolean
  /** Missing in projects of older versions, like combined_pdf. */
  clean_scans?: boolean
  jpeg_quality: number
  target_language: string
  tab: string
  output_format: string
  /** Missing in projects of older versions, which split a piece into its parts. */
  workflow?: Workflow
  part?: VoiceAssignment
  process_pages?: boolean
  combined_pdf?: boolean
  number_pieces?: boolean
  /** Percent of the size that fills the page. */
  page_scale?: number
  /** The user's table of contents. It tells what to look for when a file is split. */
  piece_list?: string
}

/** Transpositions and clefs offered in both reviews. */
export type PartOptions = {
  keys: string[]
  clefs: { Deutsch: string; English: string }[]
}
