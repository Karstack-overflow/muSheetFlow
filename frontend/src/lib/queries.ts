import type { VoiceAnalysisProgress, VoiceReviewDraft } from "@/lib/types";
import { api, serverMessage } from "@/lib/api";
import { FileInfo, Job, JobResult, Mapping, Project, ProjectSettings, VoiceAnalysis, VoiceAssignment, VoiceGroup } from "@/lib/types";
import { queryClient } from "@/main";
import { mutationOptions, queryOptions } from "@tanstack/react-query";
import { toast } from "sonner";

export const mappingsQueryOptions = () =>
  queryOptions({
    queryKey: ["mapping"],
    queryFn: async () => {
      const res = await api.get<Mapping[]>("/mapping");
      return res.data;
    },
  })

export const jobsQueryOptions = () =>
  queryOptions({
    queryKey: ["jobs"],
    queryFn: async () => {
      const res = await api.get<Job[]>("/jobs");
      return res.data;
    },
  })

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
    // mutationKey: ['invoices', 'create'],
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
    onError: (error) => {
      console.error(error);
      toast.error(`Fehler beim Löschen des Jobs.`, {
        description: error.message
      });
    }
  })
}

export const mappingSaveMutationOptions = () => {
  return mutationOptions({
    mutationFn: (mappingModified: Mapping[]) =>
      api.post("/mapping", mappingModified),
    onError: (error) => {
      console.error(error);
      toast.error(`Fehler beim Speichern der Mappings.`, {
        description: error.message
      });
    }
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

    onError: (error, variables) => {
      console.error(error);
      toast.error(`Fehler beim Erstellen des Projekts "${variables}".`, {
        description: error.message
      });
    }
  });
}

export const projectDeleteMutationOptions = () => {
  return mutationOptions({
    mutationFn: (id: string) => api.delete(`/projects/${encodeURIComponent(id)}`),
    onError: (error, variables) => {
      console.error(error);
      toast.error(`Fehler beim Löschen des Projekts "${variables}".`, {
        description: error.message
      });
    }
  })
}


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
    onError: (error, variables) => {
      console.error(error);
      toast.error(`Fehler beim Löschen der Dateien im Projekt "${variables.projectName}".`, {
        description: serverMessage(error)
      });
    }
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
    onError: (error) => {
      console.error(error);
      toast.error(`Fehler bei der Stimm-Analyse.`, { description: serverMessage(error) });
    },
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
        `/projects/${encodeURIComponent(projectName)}/files/${encodeURIComponent(filename)}/split-voices`,
        { groups, source_revision: sourceRevision },
      );
      return res.data;
    },
    onError: (error) => {
      console.error(error);
      toast.error(`Fehler beim Splitten der Stimmen.`, { description: serverMessage(error) });
    },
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