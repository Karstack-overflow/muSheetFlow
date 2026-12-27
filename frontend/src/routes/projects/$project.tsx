import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useRef, useState } from "react";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import FileList from "@/components/project/FileList";
import PartsStep from "@/components/project/PartsStep";
import PiecesWorkflow from "@/components/project/PiecesWorkflow";
import PrepareStep from "@/components/project/PrepareStep";
import ZipStep from "@/components/project/ZipStep";
import type { ProjectSettings } from "@/lib/types";
import {
  projectFilesQueryOptions,
  projectSettingsQueryOptions,
  projectSettingsMutationOptions,
} from "@/lib/queries";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import WorkDetailsCard from "@/components/project/WorkDetailsCard";
import { JobTabs } from "@/components/project/JobTabs";
import { queryClient } from "@/main";

export const Route = createFileRoute("/projects/$project")({
  component: RouteComponent,
  validateSearch: (search): { resume?: string } =>
    typeof search.resume === "string" ? { resume: search.resume } : {},
  loader: async ({ params, context: { queryClient } }) => {
    const project = decodeURIComponent(params.project);
    await Promise.all([
      queryClient.ensureQueryData(projectFilesQueryOptions(project)),
      queryClient.ensureQueryData(projectSettingsQueryOptions(project)),
    ]);
  },
  staticData: {
    getDynamicTitle: ({ params }) => decodeURIComponent(params.project),
  },
});

function RouteComponent() {
  const { project: encodedProject } = Route.useParams();
  const project = decodeURIComponent(encodedProject);

  const { data: files } = useSuspenseQuery(projectFilesQueryOptions(project));

  const { data: settings } = useSuspenseQuery(
    projectSettingsQueryOptions(project),
  );

  const [prepareFile, setPrepareFile] = useState<string | null>(null);
  const { resume } = Route.useSearch();
  const navigate = Route.useNavigate();
  const [reviewFile, setReviewFile] = useState<string | null>(() =>
    files.find((file) => file.draft && file.filename === resume)?.filename ?? null);
  const [resuming, setResuming] = useState(!!reviewFile);
  const endResume = () => {
    setResuming(false);
    if (resume) void navigate({ search: {}, replace: true });
  };
  const settingsMutation = useMutation(projectSettingsMutationOptions());

  const debounceRef = useRef<ReturnType<typeof setTimeout>>(null);
  const updateSettings = useCallback(
    (updates: Partial<ProjectSettings>) => {
      const next = { ...settings, ...updates };

      queryClient.setQueryData(["project-settings", project], next);

      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        settingsMutation.mutate({ projectName: project, settings: next });
      }, 500);
    },
    [settings, project, settingsMutation],
  );

  if (settings.workflow === "pieces") {
    return (
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold">{project}</h1>
        <PiecesWorkflow project={project} files={files} settings={settings} onSettingsChange={updateSettings} />
      </div>
    );
  }

  // Older versions had separate steps for rotation and crop.
  const tab = resuming ? "parts" : settings.tab === "rotate" || settings.tab === "crop" ? "prepare" : settings.tab;

  return (
    <div className="flex flex-col gap-2">
      <h1 className={reviewFile && tab === "parts" ? "sr-only" : "text-2xl font-semibold wrap-anywhere"}>{project}</h1>
      <Tabs
        value={files.length > 0 ? tab : "upload"}
        className="gap-3"
        onValueChange={(v) => {
          endResume();
          updateSettings({ tab: v });
        }}
      >
        <JobTabs hasFiles={files.length > 0} />

        <TabsContent value="upload" className="space-y-4">
          <WorkDetailsCard project={project} details={settings} onChange={updateSettings} />
          <FileList
            project={project}
            files={files}
            onContinue={() => updateSettings({ tab: "prepare" })}
          />
        </TabsContent>
        <TabsContent value="prepare">
          <PrepareStep
            project={project}
            files={files}
            selected={prepareFile}
            onSelect={setPrepareFile}
            settings={settings}
            onSettingsChange={updateSettings}
            onContinue={() => updateSettings({ tab: "parts" })}
          />
        </TabsContent>
        <TabsContent value="parts">
          <PartsStep
            project={project}
            files={files}
            targetLanguage={settings.target_language}
            reviewing={reviewFile}
            onReview={(file) => {
              setReviewFile(file);
              if (!file && resume) {
                endResume();
                updateSettings({ tab: "parts" });
              }
            }}
            onContinue={() => {
              endResume();
              updateSettings({ tab: "settings" });
            }}
          />
        </TabsContent>
        <TabsContent value="settings">
          <ZipStep
            project={project}
            files={files}
            settings={settings}
            onSettingsChange={updateSettings}
            onReview={(filename) => {
              setReviewFile(filename);
              updateSettings({ tab: "parts" });
            }}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
