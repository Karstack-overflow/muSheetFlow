import { useState, type ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
import { projectPagesQueryOptions } from "@/lib/queries";
import PageNavigation from "../PageNavigation";

/** One page of the project at a time, as the processing sees it. children may wrap the image. */
export default function ProjectPagePreview({ project, rotation, doSplit, children }: {
  project: string;
  rotation: number;
  doSplit: boolean;
  children?: (image: ReactElement, loading: boolean) => ReactElement;
}) {
  const { t } = useTranslation();
  const pages = useQuery(projectPagesQueryOptions(project, rotation, doSplit));
  const [selected, setSelected] = useState(0);
  const [settledUrl, setSettledUrl] = useState("");
  const [failedUrl, setFailedUrl] = useState("");

  const total = pages.data?.length ?? 0;
  const position = Math.min(selected, Math.max(0, total - 1));
  const current = pages.data?.[position];
  if (pages.isError || (pages.data && !current)) return <p role="alert">{t("voiceSplit.previewError")}</p>;

  const url = current && `${API_BASE_URL}/projects/${encodeURIComponent(project)}/files/${encodeURIComponent(current.filename)}/pages/${current.page}?base_rotation=${rotation}${current.half === null ? "" : `&half=${current.half}`}`;
  const loading = !url || settledUrl !== url;
  const image = (
    <img src={url} alt={t("voiceSplit.page", { n: position + 1 })} draggable={false}
      className={`block max-h-[75vh] max-w-full transition-opacity ${loading ? "opacity-50" : "opacity-100"}`}
      onLoad={() => setSettledUrl(url!)}
      onError={() => { setSettledUrl(url!); setFailedUrl(url!); }} />
  );

  return (
    <div className="space-y-3 rounded-xl border p-4">
      {current && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <PageNavigation page={position} total={total} onChange={setSelected} />
          <span className="min-w-0 truncate text-sm text-muted-foreground">{current.filename}</span>
        </div>
      )}
      <div className="relative flex min-h-80 items-start justify-center overflow-auto">
        {loading && (
          <Loader2 className="absolute top-32 z-10 size-10 animate-spin" aria-label={t("crop.loading")} />
        )}
        {url && (failedUrl === url
          ? <p role="alert">{t("voiceSplit.previewError")}</p>
          : children ? children(image, loading) : image)}
      </div>
    </div>
  );
}
