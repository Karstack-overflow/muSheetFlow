import { useState } from "react";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Download, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { JobStatus } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { newestFirst, zipUrl } from "@/lib/jobs";
import { isJobRunning, jobDeleteMutationOptions, jobsQueryOptions } from "@/lib/queries";
import type { Job } from "@/lib/types";
import { queryClient } from "@/main";

export const Route = createFileRoute("/jobs/")({
  component: JobsPage,
  loader: ({ context: { queryClient } }) => queryClient.ensureQueryData(jobsQueryOptions()),
});

function JobsPage() {
  const { t, i18n } = useTranslation();
  const { data: jobs } = useSuspenseQuery({
    ...jobsQueryOptions(),
    refetchInterval: ({ state }) => (state.data?.some(isJobRunning) ? 1500 : false),
  });
  const [jobToDelete, setJobToDelete] = useState<Job | null>(null);
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" });
  const deleteMutation = useMutation({
    ...jobDeleteMutationOptions(),
    onSuccess: (_, job) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"], refetchType: "all" });
      toast.success(t("jobs.deleted", { name: job.project }));
      setJobToDelete(null);
    },
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">{t("jobs.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("jobs.description")}</p>
      </div>
      {jobs.length === 0 ? (
        <p className="rounded-2xl border border-dashed px-6 py-16 text-center text-muted-foreground">{t("jobs.noJobs")}</p>
      ) : (
        <ul className="divide-y rounded-xl border bg-card">
          {newestFirst(jobs).map((job) => (
            <li key={job.id} className="relative flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 hover:bg-muted/40">
              <div className="min-w-48 flex-1">
                {/* The link covers the row, so all of it opens the parts. */}
                <Link to="/jobs/$jobid" params={{ jobid: job.id }}
                  className="font-medium outline-none after:absolute after:inset-0 focus-visible:underline">
                  {job.project}
                </Link>
                {job.created_at && (
                  <p className="text-xs text-muted-foreground tabular-nums">{date.format(new Date(job.created_at))}</p>
                )}
              </div>
              <JobStatus job={job} />
              <div className="relative ml-auto flex justify-end gap-1 sm:w-32">
                {job.result_file && (
                  <Button variant="outline" size="sm" nativeButton={false} render={<a href={zipUrl(job)} download />}>
                    <Download />{t(job.zip_outdated ? "jobs.previousZip" : "jobs.zip")}
                  </Button>
                )}
                <Button variant="ghost" size="icon-sm" className="text-muted-foreground hover:text-destructive"
                  disabled={isJobRunning(job)} onClick={() => setJobToDelete(job)}
                  aria-label={t("jobs.deleteTitle", { name: job.project })} title={t("projects.delete")}>
                  <Trash2 />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <Dialog open={jobToDelete !== null} onOpenChange={(open) => !open && setJobToDelete(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("jobs.deleteTitle", { name: jobToDelete?.project })}</DialogTitle>
            <DialogDescription>{t("jobs.deleteConfirm", { name: jobToDelete?.project })}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setJobToDelete(null)}>{t("projects.cancel")}</Button>
            <Button variant="destructive" disabled={deleteMutation.isPending}
              onClick={() => deleteMutation.mutate(jobToDelete!)}>
              {t("projects.deleteForever")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
