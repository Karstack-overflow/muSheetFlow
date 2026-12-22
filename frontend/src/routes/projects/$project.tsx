import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useCallback, useRef, useState } from "react";
import { useMutation, useQuery, useSuspenseQuery } from "@tanstack/react-query";
import FileList from "@/components/project/FileList";
import PartsStep from "@/components/project/PartsStep";
import PrepareStep from "@/components/project/PrepareStep";
import ExportSettings from "@/components/project/ExportSettings";
import type { ProjectSettings } from "@/lib/types";
import { useTranslation } from "react-i18next";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { latestJob } from "@/lib/jobs";
import {
  jobsQueryOptions,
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

  const navigate = useNavigate({ from: Route.fullPath });
  const project = decodeURIComponent(encodedProject);

  const { data: files } = useSuspenseQuery(projectFilesQueryOptions(project));

  const { data: settings } = useSuspenseQuery(
    projectSettingsQueryOptions(project),
  );

  const { t } = useTranslation();
  const { data: jobs = [] } = useQuery(jobsQueryOptions());
  const projectJobs = jobs.filter((job) => job.project.trim() === project.trim());
  const latest = latestJob(projectJobs);

  const [prepareFile, setPrepareFile] = useState<string | null>(null);
  const [reviewFile, setReviewFile] = useState<string | null>(null);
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

  // Older versions had separate steps for rotation and crop.
  const tab = settings.tab === "rotate" || settings.tab === "crop" ? "prepare" : settings.tab;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold">{project}</h1>
        {projectJobs.length > 0 && (
          <Button variant="outline" nativeButton={false}
            render={latest ? <Link to="/jobs/$jobid" params={{ jobid: latest.id }} /> : <Link to="/jobs" />}>
            {t("project.finishedParts")}
            <ArrowRight />
          </Button>
        )}
      </div>
      <Tabs
        value={files.length > 0 ? tab : "upload"}
        className="gap-4"
        onValueChange={(v) => updateSettings({ tab: v })}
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
            onReview={setReviewFile}
            onContinue={() => updateSettings({ tab: "settings" })}
          />
        </TabsContent>
        <TabsContent value="settings">
          <ExportSettings
            project={project}
            crop={{ x: settings.crop_x, y: settings.crop_y, width: settings.crop_w, height: settings.crop_h }}
            rotation={settings.rotation}
            doSplit={settings.do_split}
            autoDeskew={settings.auto_deskew ?? true}
            autoEnhance={settings.auto_enhance ?? true}
            removeWhitePages={settings.remove_white_pages ?? false}
            autoTightCrop={settings.auto_tight_crop ?? false}
            jpegQuality={settings.jpeg_quality ?? 70}
            targetLang={settings.target_language}
            outputFormat={settings.output_format || "A4 Portrait"}
            onAutoDeskewChange={(v) => updateSettings({ auto_deskew: v })}
            onAutoEnhanceChange={(v) => updateSettings({ auto_enhance: v })}
            onRemoveWhitePagesChange={(v) => updateSettings({ remove_white_pages: v })}
            onAutoTightCropChange={(v) => updateSettings({ auto_tight_crop: v })}
            onJpegQualityChange={(v) => updateSettings({ jpeg_quality: v })}
            onTargetLangChange={(v) => updateSettings({ target_language: v })}
            onOutputFormatChange={(v) => updateSettings({ output_format: v })}
            onExportStarted={(jobid) => navigate({ to: "/jobs/$jobid", params: { jobid } })}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
