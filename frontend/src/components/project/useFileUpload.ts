import { type ChangeEvent, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useDropzone } from "react-dropzone";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { api, serverMessage } from "@/lib/api";
import { namesForUpload } from "@/lib/pieces";

// The server takes a limited number of files at once, and a folder can hold hundreds.
const BATCH = 50;

/**
 * Uploads PDFs and ZIPs as soon as they are chosen or dropped. With the names already in the project,
 * whole folders can be added: known PDFs are skipped, equal names from subfolders get a number.
 */
export function useFileUpload(project: string, onUploaded: () => void, existing?: string[]) {
  const { t } = useTranslation();
  const [progress, setProgress] = useState(0);
  const { mutate: upload, isPending } = useMutation({
    mutationFn: async (files: File[]) => {
      const names = existing ? namesForUpload(files.map((file) => file.name), existing) : files.map((file) => file.name);
      const chosen = files.flatMap((file, index) => names[index] === null ? [] : [{ file, name: names[index] }]);
      const size = existing ? BATCH : files.length;
      let saved = 0;
      for (let start = 0; start < chosen.length; start += size) {
        const body = new FormData();
        const batch = chosen.slice(start, start + size);
        batch.forEach(({ file, name }) => body.append("files", file, name));
        const { data } = await api.post<{ saved_files: string[] }>(`/projects/${encodeURIComponent(project)}/upload`, body, {
          onUploadProgress: ({ loaded, total }) =>
            setProgress(Math.round((start + batch.length * loaded / (total || 1)) * 100 / chosen.length)),
        });
        saved += data.saved_files.length;
      }
      return { saved, skipped: files.length - chosen.length };
    },
    onMutate: () => setProgress(0),
    onSuccess: ({ saved, skipped }) => {
      if (saved) toast.success(t("upload.success", { count: saved }));
      if (skipped) toast.info(t("upload.skipped", { count: skipped }));
    },
    onError: (error) => toast.error(t("upload.error"), { description: serverMessage(error) }),
    // Earlier batches of a folder stay even if a later one fails.
    onSettled: onUploaded,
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
  const folder = useRef<HTMLInputElement>(null);
  const folderProps = {
    ref: folder, type: "file", multiple: true, hidden: true, webkitdirectory: "",
    onChange: (event: ChangeEvent<HTMLInputElement>) => {
      const files = [...event.target.files ?? []].filter(({ name }) => /^[^.].*\.pdf$/i.test(name));
      event.target.value = "";
      if (files.length) upload(files);
      else toast.error(t("upload.emptyFolder"));
    },
  };
  return { ...dropzone, folderProps, openFolder: () => folder.current?.click(), isUploading: isPending, progress };
}
