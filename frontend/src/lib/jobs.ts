import type { Job, ProjectSettings } from "./types";

const started = (job: Job) => (job.created_at ? Date.parse(job.created_at) : 0);

/** Newest first. Jobs without a date come from older versions, so they go last. */
export function newestFirst(jobs: Job[]) {
  return [...jobs].sort((a, b) => started(b) - started(a));
}

/** The newest result of each project. */
export function newestByProject(jobs: Job[]) {
  const newest = new Map<string, Job>();
  for (const job of newestFirst(jobs)) {
    if (!job.detached && !newest.has(job.project)) newest.set(job.project, job);
  }
  return newest;
}

/** Downloads the ZIP under the name of the project. */
export const zipUrl = (job: Job) => `/api/jobs/${job.id}/download${job.zip_outdated ? "?previous=true" : ""}`;

/** The request that processes a project with its settings. */
export function processingRequest(settings: ProjectSettings) {
  return {
    rotation: settings.rotation,
    do_split: settings.do_split,
    crop: { x: settings.crop_x, y: settings.crop_y, width: settings.crop_w, height: settings.crop_h },
    target_language: settings.target_language,
    output_format: settings.output_format || "Automatic",
    auto_deskew: settings.auto_deskew ?? true,
    auto_enhance: settings.auto_enhance ?? true,
    remove_white_pages: settings.remove_white_pages ?? false,
    auto_tight_crop: settings.auto_tight_crop ?? false,
    clean_scans: settings.clean_scans ?? false,
    jpeg_quality: settings.jpeg_quality ?? 70,
    page_scale: settings.page_scale ?? 100,
  };
}

/** Whether the pages of a job would look different with the current settings. */
export function settingsChanged(job: Job, settings: ProjectSettings) {
  const request: Record<string, unknown> = processingRequest(settings);
  if (job.target_language !== settings.target_language) return true;
  const { crop, ...rest } = job.page_settings ?? {};
  const before = { clean_scans: false, page_scale: 100, ...rest, ...(crop as Record<string, unknown> | undefined) };
  const now = { ...request, ...(request.crop as Record<string, unknown>) };
  return Object.entries(now).some(([name, value]) => name in before && before[name as keyof typeof before] !== value);
}

/** Whether the ZIP of a project with many pieces would look different if it were made now. */
export function zipOutdated(job: Job, settings: ProjectSettings, state: string) {
  const processed = job.page_settings?.process_pages === true;
  if ((job.page_settings?.combined_pdf === true) !== !!settings.combined_pdf) return true;
  if (job.state !== state || processed !== !!settings.process_pages) return true;
  return processed && settingsChanged(job, settings);
}
