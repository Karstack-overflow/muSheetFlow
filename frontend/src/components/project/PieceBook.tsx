import { useCallback, useEffect, useRef, useState } from "react";
import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowLeft, ChevronLeft, ChevronRight, Loader2, RefreshCw, Scissors } from "lucide-react";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { wholePage } from "@/lib/pdfPreparation";
import { analysisId, voiceAnalysisProgressOptions, voiceFilePath } from "@/lib/queries";
import { cn } from "@/lib/utils";
import type { FileInfo } from "@/lib/types";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Progress, ProgressLabel } from "../ui/progress";
import SheetPreview from "./SheetPreview";

type Boundary = { start: boolean; cut: number | null; title?: string; cut_title?: string; number?: string; cut_number?: string };
type Book = { revision: string; pages: Boundary[]; numbers?: number[] | null };

export default function PieceBook({ project, file, numbered, onBack, onDone }: {
  numbered: boolean;
  project: string; file: FileInfo; onBack: () => void; onDone: () => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [id, setId] = useState(analysisId);
  const [fresh, setFresh] = useState(false);
  const path = voiceFilePath(project, file.filename);
  const [index, setIndex] = useState(0);
  const [changes, setChanges] = useState<Boundary[]>();
  const [editedNumbers, setNumbers] = useState<number[]>();
  // Reopened at once, the last change may still be on its way.
  const saving = useIsMutating({ mutationKey: ["book-draft", project] }) > 0;
  const { data, error } = useQuery({
    enabled: !saving,
    queryKey: ["book", project, file.filename, numbered, id],
    queryFn: async () => (await api.post<Book>(path + `/analyze-book?progress_id=${id}&numbered=${numbered}&fresh=${fresh}`)).data,
    retry: false, staleTime: Infinity, gcTime: 0,
  });
  const { data: progress } = useQuery({
    ...voiceAnalysisProgressOptions(project, file.filename, id), enabled: !numbered && !data && !error,
  });
  const scope = { id: `book-${project}-${file.filename}` }; // The split waits for the last draft and removes it.
  const draft = useMutation({
    scope, mutationKey: ["book-draft", project],
    mutationFn: (book: Book) => api.put(path + "/book-draft", book),
  });
  const { mutate: saveDraft } = draft;
  const unsaved = useRef<Book>(undefined);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const flush = useCallback(() => {
    clearTimeout(timer.current);
    if (unsaved.current) saveDraft(unsaved.current);
    unsaved.current = undefined;
  }, [saveDraft]);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (!unsaved.current) return;
      flush();
      event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      flush();
    };
  }, [flush]);
  const split = useMutation({
    scope,
    mutationFn: (book: Book) => api.post(path + "/split-book", book),
    onSuccess: async () => {
      await Promise.all(["pieces", "project-files", "projects"].map((key) =>
        client.invalidateQueries({ queryKey: key === "projects" ? [key] : [key, project] })));
      onDone();
    },
  });
  const back = <Button variant="outline" disabled={split.isPending} onClick={onBack}><ArrowLeft />{t("project.prepare")}</Button>;
  if (error) return <div className="space-y-3">{back}<p role="alert">{serverMessage(error)}</p></div>;
  if (!data) return (
    <div className="space-y-4">
      {back}
      <Progress value={progress?.total ? progress.done * 100 / progress.total : null}>
        <ProgressLabel className="flex items-center gap-2"><Loader2 className="size-4 animate-spin" />{t("book.reading")}</ProgressLabel>
        {progress && <span className="ml-auto text-sm tabular-nums">{t("voiceSplit.progress.count", progress)}</span>}
      </Progress>
    </div>
  );

  const pages = changes ?? data.pages;
  const count = pages.reduce((sum, p) => sum + Number(p.start) + Number(p.cut !== null), 0);
  const numbers = editedNumbers ?? data.numbers;
  const valid = numbered
    ? numbers?.length === pages.length && new Set(numbers).size === pages.length
      && numbers.every((n) => Number.isInteger(n) && n >= 1 && n <= 99999)
    : count >= 2;
  const { start, cut } = pages[index];
  const change = (next: Pick<Book, "pages" | "numbers">) => {
    setChanges(next.pages);
    setNumbers(next.numbers ?? undefined);
    unsaved.current = { revision: data.revision, ...next };
    clearTimeout(timer.current);
    timer.current = setTimeout(flush, 400);
  };
  const update = (patch: Partial<Boundary>) =>
    change({ pages: pages.map((page, i) => i === index ? { ...page, ...patch } : page), numbers });
  const restart = () => {
    clearTimeout(timer.current);
    unsaved.current = undefined;
    setChanges(undefined);
    setNumbers(undefined);
    setIndex(0);
    draft.reset();
    setFresh(true);
    setId(analysisId());
  };
  const select = (i: number) => {
    setIndex(i);
    document.getElementById("book-page-" + i)?.scrollIntoView({ block: "nearest" });
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {back}
        <h3 className="min-w-0 font-medium wrap-anywhere">{file.filename}</h3>
        <Button variant="ghost" className="ml-auto" disabled={split.isPending || saving} onClick={restart} title={t("book.restartHint")}>
          <RefreshCw />{t("book.restart")}
        </Button>
        <Button disabled={!valid || split.isPending}
          onClick={() => { flush(); split.mutate({ revision: data.revision, pages, numbers }); }}>
          {split.isPending ? <Loader2 className="animate-spin" /> : <Scissors />}{t(numbered ? "book.applyPages" : "book.apply", { count })}
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">{t(numbered ? "book.numberHint" : count < 2 ? "book.single" : "book.hint")}</p>
      <p className={cn("text-xs", draft.isError ? "text-destructive" : "text-muted-foreground")} role="status">
        {draft.isError ? `${t("book.draftError")} ${serverMessage(draft.error)}` : t("book.autosaved")}
      </p>
      {numbered && !valid && <p role="alert" className="text-destructive">{t("book.invalid")}</p>}
      {file.split_source && <p className="rounded-md border border-amber-500 p-2 text-sm">{t("book.replace")}</p>}
      {split.error && <p role="alert" className="text-destructive">{serverMessage(split.error)}</p>}
      <div className="grid gap-3 md:grid-cols-[15rem_minmax(0,1fr)]">
        <nav aria-label={t("book.pages")} className="max-h-40 space-y-1 overflow-y-auto rounded-lg border p-1 md:max-h-[78vh]">
          {pages.map((page, i) => (
            <Button key={i} id={"book-page-" + i} variant={index === i ? "default" : "ghost"}
              aria-current={index === i ? "page" : undefined} onClick={() => select(i)}
              className={cn("h-auto min-h-8 w-full justify-start py-1.5 text-left text-xs whitespace-normal", index !== i && (!page.start || page.cut !== null)
                && "bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-100")}>
              <span className="w-7 shrink-0 self-start text-right tabular-nums">{i + 1}</span>
              <span className="min-w-0 space-y-1 wrap-anywhere">
                <span className="block">{numbers ? t("book.pageTitle", { n: numbers[i] })
                  : page.start ? page.title || t("book.start") : t("book.continue")}</span>
                {page.cut !== null && <span className="flex items-start gap-1">
                  <Scissors aria-label={t("preparation.position")} className="mt-0.5 size-3" />{page.cut_title || t("book.start")}
                </span>}
              </span>
            </Button>
          ))}
        </nav>
        <div className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="icon-sm" aria-label={t("preparation.previous")} disabled={!index}
              onClick={() => select(index - 1)}><ChevronLeft /></Button>
            <span className="text-sm tabular-nums">{t("voiceSplit.page", { n: index + 1 })}</span>
            <Button variant="outline" size="icon-sm" aria-label={t("preparation.next")} disabled={index === pages.length - 1}
              onClick={() => select(index + 1)}><ChevronRight /></Button>
            {numbers ? <>
              <label className="flex items-center gap-2 text-sm">
                {t("book.number")}
                <input className="w-24 rounded-md border p-2" type="number" min={1} max={99999}
                  disabled={split.isPending} value={numbers[index] || ""}
                  onChange={(e) => change({ pages, numbers: numbers.map((n, i) => i === index ? Number(e.target.value) : n) })} />
              </label>
              <Button variant="outline" disabled={!numbers[index] || split.isPending}
                onClick={() => change({ pages, numbers: numbers.map((n, i) => i > index ? numbers[index] + i - index : n) })}>
                {t("book.renumber")}
              </Button>
            </> : <>
              <label className="flex items-center gap-2 text-sm">
                <Checkbox checked={start} disabled={!index || split.isPending} onCheckedChange={(checked) => update({ start: checked })} />
                {t("book.start")}
              </label>
              <label className="flex items-center gap-2 text-sm">
                <Checkbox checked={cut !== null} disabled={split.isPending}
                  onCheckedChange={(checked) => update({ cut: checked ? data.pages[index].cut ?? 50 : null })} />
                {t("book.cut")}
              </label>
            </>}
          </div>
          {cut !== null && <label className="flex items-center gap-2 text-sm tabular-nums">
            {t("preparation.position")}
            <input type="range" min={5} max={95} step="0.01" value={cut} disabled={split.isPending} className="min-w-0 grow accent-teal-600"
              onChange={(event) => update({ cut: event.target.valueAsNumber })} />{cut} %
          </label>}
          <div className="flex justify-center rounded-lg border bg-muted/50 p-2">
            <SheetPreview edgeGrip key={index} url={API_BASE_URL + path + "/voice-preview/" + index + "?region=page&revision=" + data.revision}
              rule={{ ...wholePage, direction: cut === null ? "none" : "horizontal", position: cut ?? 50 }}
              result={false} onPosition={(position) => update({ cut: position })} onMove={() => {}} />
          </div>
        </div>
      </div>
    </div>
  );
}
