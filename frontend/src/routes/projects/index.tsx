import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useMutation, useQuery, useSuspenseQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, Download, Files, Loader2, Music, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { JobStatus, NeutralBadge, SuccessBadge, WarningBadge } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { newestByProject, zipUrl } from "@/lib/jobs";
import {
  isJobRunning, jobsQueryOptions, projectCreateMutationOptions, projectDeleteMutationOptions, projectsQueryOptions,
} from "@/lib/queries";
import type { Job, Project, Workflow } from "@/lib/types";
import { cn } from "@/lib/utils";
import { queryClient } from "@/main";

/** From this number on, a search field finds a project faster than looking through the cards. */
const SEARCH_FROM = 9;
const WORKFLOWS = [{ value: "parts", Icon: Music }, { value: "pieces", Icon: Files }] as const;

export const Route = createFileRoute("/projects/")({
  component: RouteComponent,
  loader: ({ context: { queryClient } }) => queryClient.ensureQueryData(projectsQueryOptions()),
});

function ProjectCard({ project, job, onDelete }: { project: Project; job?: Job; onDelete: () => void }) {
  const { t } = useTranslation();
  const { name, review, part_count: parts } = project;
  const Icon = project.workflow === "pieces" ? Files : Music;
  const running = isJobRunning(job);
  const zip = !review && job?.status === "completed" && job.result_file && !job.zip_outdated;
  const resume = review && !running;
  const count = review?.parts ?? parts;
  return (
    <li className="flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 shadow-xs transition-colors focus-within:border-primary hover:border-primary/50">
      <div className="flex items-center gap-2">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"
          title={t(`projects.workflows.${project.workflow}.title`)}><Icon className="size-5" aria-hidden="true" /></span>
        <h3 className="min-w-0 flex-1 text-base font-semibold wrap-anywhere">
          <Link to="/projects/$project" params={{ project: name }} className="hover:text-primary">{name}</Link>
        </h3>
        <Button variant="ghost" size="icon" className="text-muted-foreground hover:text-destructive"
          aria-label={t("projects.deleteTitle", { name })} title={t("projects.delete")} onClick={onDelete}>
          <Trash2 />
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        {resume ? <WarningBadge>{t("parts.draft")}</WarningBadge>
          : job ? <JobStatus job={job} />
          : parts ? <SuccessBadge>{t("projects.split")}</SuccessBadge>
          : <NeutralBadge>{t(project.file_count ? "projects.preparing" : "projects.new")}</NeutralBadge>}
        <span>{count !== undefined ? t("review.partCount", { count }) : t("projects.file", { count: project.file_count })}</span>
        {review && <span>· {t("voiceSplit.openCount", { count: review.open })}</span>}
      </div>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <Link to="/projects/$project" params={{ project: name }} search={resume ? { resume: review.filename } : {}}
          className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
          {t(resume ? "parts.resume" : zip ? "projects.view" : "projects.continue")}<ArrowRight className="size-4" aria-hidden="true" />
        </Link>
        {zip && <Button variant="outline" nativeButton={false} size="sm" render={<a href={zipUrl(job)} download />}>
          <Download />{t("projects.lastZip")}
        </Button>}
      </div>
    </li>
  );
}

function RouteComponent() {
  const [creating, setCreating] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [workflow, setWorkflow] = useState<Workflow>("parts");
  const [projectToDelete, setProjectToDelete] = useState<Project | null>(null);
  const [deleteJobs, setDeleteJobs] = useState(false);
  const [search, setSearch] = useState("");
  const jobs = useQuery({
    ...jobsQueryOptions(),
    refetchInterval: ({ state }) => (state.data?.some(isJobRunning) ? 1500 : false),
  });
  const newestJob = newestByProject(jobs.data ?? []);
  const projectJobs = (jobs.data ?? []).filter((job) => !job.detached && job.project.trim() === projectToDelete?.name.trim());
  const jobRunning = projectJobs.some(isJobRunning);
  const { data: projects } = useSuspenseQuery(projectsQueryOptions());
  const navigate = useNavigate({ from: Route.fullPath });
  const { t } = useTranslation();
  const name = newProjectName.trim();
  const shown = projects.filter((project) => project.name.toLowerCase().includes(search.trim().toLowerCase()));

  const newProjectMutation = useMutation({
    ...projectCreateMutationOptions(),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      toast.success(t("projects.created", { name: variables.name }));
      navigate({ to: `/projects/$project`, params: { project: variables.name } });
    },
  });

  const deleteProjectMutation = useMutation({
    ...projectDeleteMutationOptions(),
    onSuccess: (_, { name }) => {
      // A later project with this name must not restore the old settings, files or voice analysis.
      for (const key of ["project-settings", "project-files", "pieces", "pdf-preparation", "voice-analysis", "voice-analysis-id"]) {
        queryClient.removeQueries({ queryKey: [key, name] });
      }
      queryClient.removeQueries({ queryKey: ["jobs", "project", name] });
      queryClient.invalidateQueries({
        queryKey: ["projects"],
        refetchType: "all",
      });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      toast.success(t("projects.deleted", { name: projectToDelete?.name }));
      setProjectToDelete(null);
    },
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("projects.continueProject")}</h1>
        {projects.length > 0 && <Button size="lg" variant={creating ? "outline" : "default"}
          aria-expanded={creating} onClick={() => setCreating(!creating)}>
          {!creating && <Plus />}{t(creating ? "projects.cancel" : "projects.newProject")}
        </Button>}
      </header>
      {(creating || projects.length === 0) && <form className="card-highlight space-y-4 rounded-2xl p-5 sm:p-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (name && !newProjectMutation.isPending) newProjectMutation.mutate({ name, workflow });
        }}>
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">{t("projects.newProject")}</h2>
          <p className="text-muted-foreground">{t("projects.newProjectDesc")}</p>
        </div>
        <fieldset className="grid gap-2 sm:grid-cols-2">
          <legend className="mb-2 text-sm font-medium">{t("projects.workflow")}</legend>
          {WORKFLOWS.map(({ value, Icon }) => (
            <label key={value} className={cn(
              "flex cursor-pointer gap-3 rounded-xl border bg-background p-3 has-focus-visible:ring-3 has-focus-visible:ring-ring/50",
              workflow === value ? "border-primary ring-1 ring-primary" : "hover:border-primary/50")}>
              <input type="radio" name="workflow" value={value} checked={workflow === value} className="sr-only"
                onChange={() => setWorkflow(value)} />
              <Icon className={cn("mt-0.5 size-5 shrink-0", workflow === value ? "text-primary" : "text-muted-foreground")} aria-hidden="true" />
              <span>
                <span className="block font-medium">{t(`projects.workflows.${value}.title`)}</span>
                <span className="block text-sm text-muted-foreground">{t(`projects.workflows.${value}.text`)}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input className="h-11 bg-background" aria-label={t("projects.name")} placeholder={t(`projects.workflows.${workflow}.placeholder`)}
            value={newProjectName} onChange={(event) => setNewProjectName(event.target.value)} />
          <Button type="submit" className="h-11 px-5" disabled={newProjectMutation.isPending || !name}>
            {newProjectMutation.isPending ? <Loader2 className="animate-spin" /> : <Plus />}
            {t("projects.startProject")}
          </Button>
        </div>
      </form>}

      <section className="space-y-3">
        {projects.length >= SEARCH_FROM && (
          <Input type="search" className="max-w-80" value={search} onChange={(event) => setSearch(event.target.value)}
            aria-label={t("projects.search")} placeholder={t("projects.search")} />
        )}
        {shown.length === 0 && projects.length > 0 && <p className="text-muted-foreground">{t("projects.noResults")}</p>}
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {shown.map((project) => (
            <ProjectCard key={project.name} project={project} job={newestJob.get(project.name)} onDelete={() => {
              setDeleteJobs(false);
              setProjectToDelete(project);
            }} />
          ))}
        </ul>
      </section>

      <Dialog
        open={projectToDelete !== null}
        onOpenChange={(open) => !open && setProjectToDelete(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("projects.deleteTitle", { name: projectToDelete?.name })}</DialogTitle>
            <DialogDescription>{t("projects.deleteWarning")}</DialogDescription>
          </DialogHeader>
          {jobRunning ? (
            <p role="status" className="rounded-lg bg-amber-500/10 p-3 text-sm">{t("projects.jobRunning")}</p>
          ) : projectJobs.length > 0 && (
            <div className="space-y-1">
              <Label className="font-normal">
                <Checkbox checked={deleteJobs} onCheckedChange={(checked) => setDeleteJobs(checked === true)} />
                {t("projects.deleteJobs", { count: projectJobs.length })}
              </Label>
              <p className="pl-6 text-xs text-muted-foreground">{t("projects.deleteJobsHint")}</p>
            </div>
          )}
          <DialogFooter className="mt-4">
            <Button
              variant="outline"
              onClick={() => setProjectToDelete(null)}
            >
              {t("projects.cancel")}
            </Button>
            <Button
              variant="destructive"
              disabled={jobs.isFetching || jobRunning || deleteProjectMutation.isPending}
              onClick={() => deleteProjectMutation.mutate({ name: projectToDelete!.name, deleteJobs })}
            >
              {t("projects.deleteForever")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
