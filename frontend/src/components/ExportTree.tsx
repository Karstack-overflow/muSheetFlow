import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronRight, FileJson, FileMusic, Folder, Search, ZoomIn } from "lucide-react";
import { WarningBadge } from "./StatusBadges";
import { Input } from "./ui/input";
import PagePreview from "./PagePreview";

type ExportFile = {
  path: string;
  source: string;
  pages?: number | null;
  renamed?: boolean;
  url: (page: number) => string;
};

/** The actual paths from the server. Filtering this view never changes the ZIP. */
export default function ExportTree({ files, manifest = false }: { files: ExportFile[]; manifest?: boolean }) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<ExportFile>();
  const [filter, setFilter] = useState("");
  const folders = new Map<string, ExportFile[]>();
  const query = filter.trim().toLowerCase();
  const matching = (name: string) => name.toLowerCase().includes(query);
  for (const file of files) {
    const folder = file.path.substring(0, file.path.lastIndexOf("/"));
    if (!folders.has(folder)) folders.set(folder, []);
    if (matching(file.path)) folders.get(folder)!.push(file);
  }
  const registers = [...folders.keys()].filter(Boolean).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  const adjusted = files.filter((file) => file.renamed).length;
  const showManifest = manifest && matching("manifest.json");
  const list = (entries: ExportFile[]) => (
    <ul className="space-y-0.5">
      {entries.map((file) => (
        <li key={file.path}>
          <button type="button" className="flex w-full items-center gap-2 rounded-md p-2 text-left hover:bg-primary/10 focus-visible:outline-primary"
            onClick={() => setSelected(file)} title={file.source}>
            <FileMusic className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span className="min-w-0 flex-1 wrap-anywhere">
              {file.path.slice(file.path.lastIndexOf("/") + 1)}
              {file.renamed && <span className="ml-1 inline-block"><WarningBadge>{t("scoreExport.renamed")}</WarningBadge></span>}
            </span>
            {!!file.pages && <span className="hidden text-xs text-muted-foreground sm:inline">{t("review.pageCount", { count: file.pages })}</span>}
            <ZoomIn className="size-4 shrink-0 text-primary" aria-hidden="true" />
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <section className="min-w-0 space-y-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{t("scoreExport.contents")}</h3>
        <span className="text-muted-foreground">
          {registers.length > 0 && t("scoreExport.folders", { count: registers.length }) + " · "}
          {t("scoreExport.pdfCount", { count: files.length })}
        </span>
      </div>
      {adjusted > 0 && <p className="rounded-lg bg-amber-500/10 p-2 text-amber-900 dark:text-amber-200">
        {t("scoreExport.adjusted", { count: adjusted })}
      </p>}
      {files.length > 6 && <label className="relative block">
        <Search className="absolute top-2 left-2.5 size-4 text-muted-foreground" aria-hidden="true" />
        <Input type="search" className="pl-8" value={filter} onChange={(event) => setFilter(event.target.value)}
          aria-label={t("scoreExport.find")} placeholder={t("scoreExport.find")} />
      </label>}
      <div className="divide-y rounded-xl border">
        {registers.map((folder) => {
          const entries = folders.get(folder)!;
          return entries.length > 0 && (
            <details key={folder + (query ? "/search" : "")} open className="group">
              <summary className="flex cursor-pointer list-none items-center gap-2 bg-muted/50 px-3 py-2.5 font-medium">
                <ChevronRight className="size-4 shrink-0 transition-transform group-open:rotate-90" aria-hidden="true" />
                <Folder className="size-4 shrink-0 text-primary" aria-hidden="true" />
                <span className="wrap-anywhere">{folder}</span>
                <span className="ml-auto text-xs text-muted-foreground">{entries.length}</span>
              </summary>
              <div className="ml-5 border-l py-1 pr-1 pl-2">{list(entries)}</div>
            </details>
          );
        })}
        {!!folders.get("")?.length && <div className="p-1">{list(folders.get("")!)}</div>}
        {showManifest && <p className="flex items-center gap-2 p-3 text-muted-foreground">
          <FileJson className="size-4 shrink-0" aria-hidden="true" />
          <span>manifest.json · {t("scoreExport.manifest")}</span>
        </p>}
        {!showManifest && ![...folders.values()].some((entries) => entries.length) &&
          <p className="p-3 text-muted-foreground">{t("scoreExport.noResults")}</p>}
      </div>
      {selected && <PagePreview title={selected.path} description={selected.source}
        urls={Array.from({ length: selected.pages || 1 }, (_, page) => selected.url(page))}
        onClose={() => setSelected(undefined)} />}
    </section>
  );
}
