import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useMutation, useQuery, useSuspenseQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Files, Loader2, Music, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { JobStatus } from "@/components/StatusBadges";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { newestByProject } from "@/lib/jobs";
import {
  isJobRunning, jobsQueryOptions, projectCreateMutationOptions, projectDeleteMutationOptions, projectsQueryOptions,
} from "@/lib/queries";
import type { Project, Workflow } from "@/lib/types";
import { cn } from "@/lib/utils";
import { queryClient } from "@/main";

/** From this number on, a search field finds a project faster than looking through the cards. */
const SEARCH_FROM = 9;
const WORKFLOWS = [{ value: "parts", Icon: Music }, { value: "pieces", Icon: Files }] as const;

export const Route = createFileRoute("/projects/")({
  component: RouteComponent,
  loader: ({ context: { queryClient } }) => queryClient.ensureQueryData(projectsQueryOptions()),
});

function RouteComponent() {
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
    <div className="space-y-8">
      <form className="card-highlight mx-auto max-w-2xl space-y-4 rounded-2xl p-6 sm:p-8"
        onSubmit={(event) => {
          event.preventDefault();
          if (name && !newProjectMutation.isPending) newProjectMutation.mutate({ name, workflow });
        }}>
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold">{t("projects.newProject")}</h1>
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
      </form>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">{t("projects.continueProject")}</h2>
          {projects.length >= SEARCH_FROM && (
            <Input type="search" className="max-w-64" value={search} onChange={(event) => setSearch(event.target.value)}
              aria-label={t("projects.search")} placeholder={t("projects.search")} />
          )}
        </div>
        {projects.length === 0 && <p className="text-muted-foreground">{t("projects.empty")}</p>}
        <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((project) => (
            <li key={project.name}
              className="relative flex items-center gap-3 rounded-xl border bg-card p-4 transition-colors focus-within:border-primary hover:border-primary">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary"
                title={t(`projects.workflows.${project.workflow}.title`)}>
                {project.workflow === "pieces" ? <Files className="size-5" aria-hidden="true" />
                  : <Music className="size-5" aria-hidden="true" />}
              </span>
              <div className="min-w-0 grow">
                {/* The link covers the card, so all of it opens the project. */}
                <Link to="/projects/$project" params={{ project: project.name }}
                  className="block truncate font-medium outline-none after:absolute after:inset-0">
                  {project.name}
                </Link>
                <div className="mt-0.5 flex h-5 items-center gap-2 text-sm text-muted-foreground">
                  {newestJob.has(project.name)
                    ? <JobStatus job={newestJob.get(project.name)!} />
                    : t("projects.file", { count: project.file_count })}
                </div>
              </div>
              <Button variant="ghost" size="icon" className="relative text-muted-foreground hover:text-destructive"
                aria-label={t("projects.deleteTitle", { name: project.name })} title={t("projects.delete")}
                onClick={() => {
                  setDeleteJobs(false);
                  setProjectToDelete(project);
                }}>
                <Trash2 />
              </Button>
            </li>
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
