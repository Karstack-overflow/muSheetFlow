import i18n from "@/i18n/i18n";
import { api, serverMessage } from "@/lib/api";
import type {
  FileInfo, Job, JobResult, Mapping, PartOptions, Project, ProjectPage, ProjectSettings, VoiceAnalysis, VoiceAnalysisProgress,
  VoiceAssignment, VoiceGroup, VoiceReviewDraft,
} from "@/lib/types";
import { queryClient } from "@/main";
import { mutationOptions, queryOptions } from "@tanstack/react-query";
import { toast } from "sonner";

function showError(action: string) {
  return (error: unknown) => {
    console.error(error);
    toast.error(i18n.t(`errors.${action}`), { description: serverMessage(error) });
  };
}

export const mappingsQueryOptions = () =>
  queryOptions({
    queryKey: ["mapping"],
    queryFn: async () => {
      const res = await api.get<Mapping[]>("/mapping");
      return res.data;
    },
  })

export const partOptionsQueryOptions = () =>
  queryOptions({
    queryKey: ["part-options"],
    queryFn: async () => (await api.get<PartOptions>("/part-options")).data,
  })

export const partOptionsSaveMutationOptions = () =>
  mutationOptions({
    mutationFn: async (options: PartOptions) => (await api.put<PartOptions>("/part-options", options)).data,
    onError: showError("partOptionsSave"),
  })

export const jobsQueryOptions = () =>
  queryOptions({
    queryKey: ["jobs"],
    queryFn: async () => {
      const res = await api.get<Job[]>("/jobs");
      return res.data;
    },
  })

export const isJobRunning = (job: Job | undefined) => job?.status === "pending" || job?.status === "processing";

export const jobDetailsQueryOptions = (jobId: string) =>
  queryOptions({
    queryKey: ["jobs", jobId],
    queryFn: async () => {
      const res = await api.get<Job>(`/jobs/${jobId}`);
      return res.data;
    },

  })

export const jobResultsQueryOptions = (jobId: string) =>
  queryOptions({
    queryKey: ["jobs", jobId, "results"],
    queryFn: async () => {
      const res = await api.get<JobResult[]>(`/jobs/${jobId}/results`);
      return res.data;
    },
  })

export const jobLanguageMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ newLang, jobId }: { newLang: string; jobId: string }) =>
      api.post(`/jobs/${jobId}/language`, { language: newLang }),
    onSuccess: (_, { jobId }) => queryClient.invalidateQueries({
      queryKey: ["jobs", jobId],
      refetchType: "all",
    }),
  })
}

export const jobRefreshMutationOptions = () => {
  return mutationOptions({
    mutationFn: () =>
      api.put(`/jobs`),
    onSuccess: () => queryClient.invalidateQueries({
      queryKey: ["jobs"],
      refetchType: "all",
    }),
  })
}

export const jobResultsMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ results, jobId }: { results: JobResult[]; jobId: string }) =>
      api.post(`/jobs/${jobId}/results`, results),
    onSuccess: (_, { jobId }) => queryClient.invalidateQueries({
      queryKey: ["jobs", jobId],
      refetchType: "all",
    }),
  })
}

export const jobDeleteMutationOptions = () => {
  return mutationOptions({
    mutationFn: (job: Job) => api.delete(`/jobs/${job.id}`),
    onError: showError("jobDelete")
  })
}

export const mappingSaveMutationOptions = () => {
  return mutationOptions({
    mutationFn: (mappingModified: Mapping[]) =>
      api.post("/mapping", mappingModified),
    onError: showError("mappingSave")
  })
}

export const projectsQueryOptions = () =>
  queryOptions({
    queryKey: ['projects'],
    queryFn: async () => {
      const res = await api.get<Project[]>('/projects');
      return res.data || [];
    }
  })


export const projectCreateMutationOptions = () => {
  return mutationOptions({
    mutationFn: (newProjectName: string) => {
      return api.post("/projects/", { name: newProjectName.trim() });
    },

    onError: showError("projectCreate")
  });
}

export const projectDeleteMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ name, deleteJobs }: { name: string; deleteJobs: boolean }) =>
      api.delete(`/projects/${encodeURIComponent(name)}`, { params: { delete_jobs: deleteJobs } }),
    onError: showError("projectDelete")
  })
}


export const projectPagesQueryOptions = (projectName: string, rotation: number, doSplit: boolean) =>
  queryOptions({
    queryKey: ["project-files", projectName, "pages", rotation, doSplit],
    queryFn: async () =>
      (await api.get<ProjectPage[]>(`/projects/${encodeURIComponent(projectName)}/pages`, {
        params: { base_rotation: rotation, do_split: doSplit },
      })).data,
  })

export const projectFilesQueryOptions = (projectName: string) =>
  queryOptions({
    queryKey: ["project-files", projectName],
    queryFn: async () => {
      const res = await api.get<FileInfo[]>(`/projects/${encodeURIComponent(projectName)}/files`);
      return res.data || [];
    },
  })

export const projectFilesDeleteMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ projectName, files }: { projectName: string; files: string[] }) => api.delete(`/projects/${encodeURIComponent(projectName)}/files`, { data: files }),
    onError: showError("filesDelete")
  });
}

export function voiceFilePath(project: string, filename: string) {
  return `/projects/${encodeURIComponent(project)}/files/${encodeURIComponent(filename)}`;
}

export const voiceAnalysisProgressOptions = (project: string, filename: string, progressId: string) =>
  queryOptions({
    queryKey: ["voice-analysis-progress", project, filename, progressId],
    queryFn: async ({ signal }) => {
      const res = await api.get<VoiceAnalysisProgress | null>(
        `${voiceFilePath(project, filename)}/voice-analysis-progress/${progressId}`, { signal },
      );
      return res.data;
    },
    refetchInterval: 750,
    retry: false,
    gcTime: 0,
  });

export const analyzeVoicesMutationOptions = () => {
  return mutationOptions({
    mutationFn: async ({ projectName, filename, targetLanguage, progressId, revision }: {
      projectName: string; filename: string; targetLanguage: string; progressId: string; revision?: string;
    }) => {
      const res = await api.post<VoiceAnalysis | { draft: VoiceReviewDraft }>(
        `${voiceFilePath(projectName, filename)}/analyze-voices?target_language=${encodeURIComponent(targetLanguage)}&resume_draft=true&progress_id=${progressId}${revision ? "&revision=" + revision : ""}`,
      );
      return res.data;
    },
    onError: showError("voiceAnalysis"),
  });
}

export const splitVoicesMutationOptions = () => {
  return mutationOptions({
    mutationFn: async ({
      projectName,
      filename,
      groups,
      sourceRevision,
    }: {
      projectName: string;
      filename: string;
      sourceRevision: string;
      groups: (Pick<VoiceGroup, "name" | "pages"> & { assignment?: VoiceAssignment })[];
    }) => {
      const res = await api.post<{ status: string; created_files: string[] }>(
        `${voiceFilePath(projectName, filename)}/split-voices`,
        { groups, source_revision: sourceRevision },
      );
      return res.data;
    },
    onError: showError("voiceSplit"),
  });
}

export const projectSettingsQueryOptions = (projectName: string) =>
  queryOptions({
    queryKey: ["project-settings", projectName],
    queryFn: async () => {
      const res = await api.get<ProjectSettings>(`/projects/${encodeURIComponent(projectName)}/settings`);
      return res.data;
    },
  })

export const projectSettingsMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ projectName, settings }: { projectName: string; settings: ProjectSettings }) =>
      api.put(`/projects/${encodeURIComponent(projectName)}/settings`, settings),
    onMutate: async ({ projectName, settings }) => {
      await queryClient.cancelQueries({ queryKey: ["project-settings", projectName] });
      queryClient.setQueryData(["project-settings", projectName], settings);
    },
  });
}
