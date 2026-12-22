import type { Job } from "./types";

const started = (job: Job) => (job.created_at ? Date.parse(job.created_at) : 0);

/** Newest first. Jobs without a date come from older versions, so they go last. */
export function newestFirst(jobs: Job[]) {
  return [...jobs].sort((a, b) => started(b) - started(a));
}

/** The job a project should link to, or undefined if it is unclear which one is newest. */
export function latestJob(jobs: Job[]) {
  const [latest] = newestFirst(jobs);
  return jobs.length === 1 || latest?.created_at ? latest : undefined;
}
