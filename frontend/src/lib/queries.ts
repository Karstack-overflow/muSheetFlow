import i18n from "@/i18n/i18n";
import { api, serverMessage } from "@/lib/api";
import type {
  FileInfo, Job, JobResult, Mapping, PartOptions, Piece, PieceField, Project, ProjectSettings, VoiceAnalysis, VoiceAnalysisProgress,
  VoiceAssignment, VoiceGroup, VoiceReviewDraft, Workflow,
} from "@/lib/types";
import { queryClient } from "@/main";
import { mutationOptions, queryOptions, skipToken } from "@tanstack/react-query";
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

/** The newest job of a project and the PDFs that changed since it read them. */
export const projectProcessingQueryOptions = (project: string) =>
  queryOptions({
    queryKey: ["jobs", "project", project],
    queryFn: async () =>
      (await api.get<{ job: Job | null; outdated_files: string[] }>(
        `/projects/${encodeURIComponent(project)}/processing`)).data,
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
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  })
}

export const jobResultsMutationOptions = () => {
  return mutationOptions({
    mutationFn: ({ results, jobId }: { results: JobResult[]; jobId: string }) =>
      api.post(`/jobs/${jobId}/results`, results),
    onSuccess: (_, { jobId, results }) => {
      queryClient.setQueryData(jobResultsQueryOptions(jobId).queryKey, results);
      // A changed selection or label can invalidate a previously finished ZIP.
      const refresh = queryClient.invalidateQueries({ queryKey: ["jobs", jobId], exact: true });
      queryClient.invalidateQueries({ queryKey: ["jobs"], exact: true });
      // Reviewed parts are also kept with the project.
      queryClient.invalidateQueries({ queryKey: ["project-files"] });
      return refresh;
    },
    onError: showError("jobResults"),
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
    mutationFn: ({ name, workflow }: { name: string; workflow: Workflow }) =>
      api.post("/projects/", { name: name.trim(), workflow }),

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

/** Every PDF of a project as a piece with title, composer and arranger. */
export const piecesQueryOptions = (project: string) =>
  queryOptions({
    queryKey: ["pieces", project],
    queryFn: async () =>
      (await api.get<{ running: boolean; state: string; names: string[]; pieces: Piece[] }>(
        `/projects/${encodeURIComponent(project)}/pieces`)).data,
  });

export const pieceSaveMutationOptions = (project: string, filename: string) =>
  mutationOptions({
    /** Fields to change, or "confirm" to accept all of them as they are. */
    mutationFn: async (entry: Partial<Record<PieceField | "number", string>> | "confirm") => {
      const path = `${voiceFilePath(project, filename)}/piece`;
      return (await (entry === "confirm" ? api.post<Pick<Piece, PieceField | "number">>(`${path}/confirmation`)
        : api.put<Pick<Piece, PieceField | "number">>(path, entry))).data;
    },
    // One after the other, so that a confirmation includes the text entered just before.
    scope: { id: `piece-${project}-${filename}` },
    onSuccess: async (saved) => {
      const { queryKey } = piecesQueryOptions(project);
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData(queryKey, (data) => data && {
        ...data, pieces: data.pieces.map((piece) => (piece.filename === filename ? { ...piece, ...saved } : piece)),
      });
      queryClient.invalidateQueries({ queryKey });
    },
    onError: showError("pieceSave"),
  });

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

const voiceAnalysisKey = (project: string, filename: string, language: string) =>
  ["voice-analysis", project, filename, language];

/** The id under which a running analysis reports its progress. */
export const voiceAnalysisIdOptions = (project: string, filename: string, language: string) =>
  queryOptions<string>({
    queryKey: ["voice-analysis-id", project, filename, language],
    queryFn: skipToken,
    gcTime: Infinity,
  });

// getRandomValues also works on HTTP when the app is opened on the local network.
export const analysisId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
  (byte) => byte.toString(16).padStart(2, "0")).join("");

/** An analysis takes minutes, so it goes on while another step or page is open. */
export const voiceAnalysisQueryOptions = (project: string, filename: string, language: string) =>
  queryOptions({
    queryKey: voiceAnalysisKey(project, filename, language),
    queryFn: async () => {
      const id = analysisId();
      queryClient.setQueryData(voiceAnalysisIdOptions(project, filename, language).queryKey, id);
      const res = await api.post<VoiceAnalysis | { draft: VoiceReviewDraft }>(
        `${voiceFilePath(project, filename)}/analyze-voices?target_language=${encodeURIComponent(language)}&resume_draft=true&progress_id=${id}`,
      );
      return res.data;
    },
    staleTime: Infinity,
    retry: false,
  });

/** Analyze again next time, because the PDF, its preparation or its split changed. */
export const forgetVoiceAnalyses = (project: string, filename?: string) =>
  queryClient.removeQueries({ queryKey: ["voice-analysis", project, ...(filename ? [filename] : [])] });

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
    // The common part is in the names of the pieces.
    onSuccess: (_, { projectName }) => queryClient.invalidateQueries({ queryKey: ["pieces", projectName] }),
  });
}
