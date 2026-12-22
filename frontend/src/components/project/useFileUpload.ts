import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useDropzone } from "react-dropzone";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { api, serverMessage } from "@/lib/api";

/** Uploads PDFs and ZIPs as soon as they are chosen or dropped. */
export function useFileUpload(project: string, onUploaded: () => void) {
  const { t } = useTranslation();
  const [progress, setProgress] = useState(0);
  const { mutate: upload, isPending } = useMutation({
    mutationFn: (files: File[]) => {
      const body = new FormData();
      files.forEach((file) => body.append("files", file));
      return api.post<{ saved_files: string[] }>(`/projects/${encodeURIComponent(project)}/upload`, body, {
        onUploadProgress: ({ loaded, total }) => setProgress(Math.round(loaded * 100 / (total || 1))),
      });
    },
    onMutate: () => setProgress(0),
    onSuccess: ({ data }) => {
      onUploaded();
      toast.success(t("upload.success", { count: data.saved_files.length }));
    },
    onError: (error) => toast.error(t("upload.error"), { description: serverMessage(error) }),
  });
  const dropzone = useDropzone({
    accept: { "application/pdf": [".pdf"], "application/zip": [".zip"] },
    noClick: true,
    noKeyboard: true,
    disabled: isPending,
    onDropAccepted: (files) => upload(files),
    onDropRejected: (files) =>
      toast.error(t("upload.rejected"), { description: files.map(({ file }) => file.name).join(", ") }),
  });
  return { ...dropzone, isUploading: isPending, progress };
}
