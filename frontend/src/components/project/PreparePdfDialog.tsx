import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, Columns2, File, Loader2,
  RotateCcw, Rows2, Scissors,
} from "lucide-react";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { voiceFilePath } from "@/lib/queries";
import { setRule, sheetNumbers, wholePage, type PageRule, type Preparation, type PreparationInfo } from "@/lib/pdfPreparation";
import { Button } from "../ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "../ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import SheetPreview from "./SheetPreview";

const directions = { none: File, horizontal: Rows2, vertical: Columns2 } as const;
const sides = ["top", "bottom", "left", "right"] as const;

function RuleEditor({ rule, change }: { rule: PageRule; change: (next: PageRule) => void }) {
  const { t } = useTranslation();
  return (
    <>
      <fieldset className="space-y-2">
        <legend className="font-medium">{t("preparation.direction")}</legend>
        <div className="grid grid-cols-3 gap-1">
          {(Object.keys(directions) as PageRule["direction"][]).map((direction) => {
            const Icon = directions[direction];
            const active = direction === rule.direction;
            return (
              <Button key={direction} variant={active ? "default" : "outline"} aria-pressed={active}
                className="h-16 flex-col px-1 text-xs" onClick={() => {
                  if (!active) change({ ...rule, direction, keep: "both", position: 50 });
                }}>
                <Icon className="size-5" />{t(`preparation.${direction}`)}
              </Button>
            );
          })}
        </div>
      </fieldset>

      {rule.direction !== "none" && <>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label htmlFor="cut-position" className="font-medium">{t("preparation.position")}</label>
            <span className="ml-auto tabular-nums">{rule.position} %</span>
            <Button variant="ghost" size="icon-sm" aria-label={t("preparation.center")} title={t("preparation.center")}
              onClick={() => change({ ...rule, position: 50 })}><RotateCcw /></Button>
          </div>
          <input id="cut-position" type="range" min={5} max={95} step={0.5} value={rule.position}
            className="block w-full accent-teal-600" onChange={(e) => change({ ...rule, position: e.target.valueAsNumber })} />
          <p className="text-xs text-muted-foreground">{t("preparation.drag")}</p>
        </div>
        <fieldset className="space-y-2">
          <legend className="font-medium">{t("preparation.keep")}</legend>
          <div className="grid grid-cols-3 gap-1">
            {(["both", "first", "second"] as const).map((keep) => (
              <Button key={keep} variant={keep === rule.keep ? "default" : "outline"} size="sm"
                aria-pressed={keep === rule.keep} onClick={() => change({ ...rule, keep })}>
                {t(keep === "both" ? "preparation.both" : `preparation.${rule.direction}_${keep}`)}
              </Button>
            ))}
          </div>
        </fieldset>
      </>}

      <details className="border-t pt-3">
        <summary className="cursor-pointer font-medium">{t("preparation.trim")}</summary>
        {sides.map((side) => (
          <label key={side} className="mt-3 grid grid-cols-[4rem_1fr_3rem] items-center gap-1 text-xs">
            {t(`preparation.${side}`)}
            <input type="range" className="w-full min-w-0 accent-teal-600" min={0} max={45} step={0.5}
              value={rule.margins[side]} onChange={(e) => change({
                ...rule, margins: { ...rule.margins, [side]: e.target.valueAsNumber },
              })} />
            <span className="text-right tabular-nums">{rule.margins[side]} %</span>
          </label>
        ))}
        <Button variant="link" size="sm" onClick={() => change({ ...rule, margins: wholePage.margins })}>
          {t("preparation.resetMargins")}
        </Button>
      </details>
    </>
  );
}

export default function PreparePdfDialog({ project, filename, onClose, onContinue }: {
  project: string; filename: string; onClose: () => void; onContinue: (revision: string) => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const path = voiceFilePath(project, filename);
  const [page, setPage] = useState(0);
  const [edited, setEdited] = useState<Preparation>();
  const [result, setResult] = useState(false);
  const [discard, setDiscard] = useState(false);
  const { data, error } = useQuery({
    queryKey: ["pdf-preparation", project, filename],
    queryFn: async () => (await api.get<PreparationInfo>(path + "/preparation")).data,
    staleTime: Infinity, gcTime: 0, retry: false,
  });
  const plan = edited ?? data?.plan;
  const changed = !!data && JSON.stringify(plan) !== JSON.stringify(data.plan);
  const needsDiscard = changed && data?.has_draft;

  const save = useMutation({
    mutationFn: async (start: boolean) => {
      if (!changed && data) return { start, revision: data.revision };
      const response = await api.put<{ revision: string }>(path + "/preparation", {
        revision: data?.revision, plan, discard_draft: !!needsDiscard && discard,
      });
      return { start, revision: response.data.revision };
    },
    onSuccess: ({ start, revision }) => {
      client.invalidateQueries({ queryKey: ["project-files", project] });
      if (start) onContinue(revision);
      else onClose();
    },
  });

  const blocked = save.isPending || (needsDiscard && !discard);
  const count = data?.page_count ?? 0;
  const sheets = Array.from({ length: count }, (_, index) => ({
    value: index,
    label: t("preparation.index", { n: index + 1, total: count }) + (plan?.exceptions[index] ? " •" : ""),
  }));
  const { first, total } = plan ? sheetNumbers(plan, count, page) : { first: 0, total: 0 };
  const exception = plan?.exceptions[page];
  const rule = exception ?? plan?.standard;
  const url = `${API_BASE_URL}${path}/voice-preview/${page}?region=original&revision=${data?.revision}`;
  const close = () => { if (!save.isPending) onClose(); };

  return (
    <Dialog open onOpenChange={(open) => { if (!open) close(); }}>
      <DialogContent className="flex max-h-[95dvh] flex-col gap-3 sm:max-w-[min(70rem,96vw)]">
        <DialogHeader className="gap-1 pr-8">
          <DialogTitle>{t("preparation.title")}</DialogTitle>
          <DialogDescription className="truncate">{filename}</DialogDescription>
        </DialogHeader>
        {error ? <p role="alert">{serverMessage(error)}</p> : !data || !plan || !rule ? (
          <Loader2 className="mx-auto my-10 animate-spin" />
        ) : (
          <div className="grid min-h-0 gap-4 overflow-y-auto max-md:auto-rows-max md:grid-cols-[minmax(0,1fr)_21rem]">
            <div className="flex min-h-0 flex-col overflow-hidden rounded-lg border bg-muted/50">
              <div className="flex flex-wrap items-center justify-between gap-1 border-b bg-background p-2">
                <div className="flex items-center">
                  <Button variant="ghost" size="icon-sm" aria-label={t("preparation.start")}
                    disabled={!page} onClick={() => setPage(0)}><ChevronFirst /></Button>
                  <Button variant="ghost" size="icon-sm" aria-label={t("preparation.previous")}
                    disabled={!page} onClick={() => setPage(page - 1)}><ChevronLeft /></Button>
                  <Select value={page} items={sheets} onValueChange={(index) => setPage(index ?? 0)}>
                    <SelectTrigger size="sm" aria-label={t("preparation.sheet")}><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {sheets.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
                    </SelectContent>
                  </Select>
                  <Button variant="ghost" size="icon-sm" aria-label={t("preparation.next")}
                    disabled={page === count - 1} onClick={() => setPage(page + 1)}><ChevronRight /></Button>
                  <Button variant="ghost" size="icon-sm" aria-label={t("preparation.end")}
                    disabled={page === count - 1} onClick={() => setPage(count - 1)}><ChevronLast /></Button>
                </div>
                <div className="flex rounded-lg bg-muted p-0.5">
                  {[false, true].map((show) => (
                    <Button key={String(show)} variant={result === show ? "outline" : "ghost"} size="sm"
                      aria-pressed={result === show} onClick={() => setResult(show)}>
                      {t(show ? "preparation.result" : "preparation.cut")}
                    </Button>
                  ))}
                </div>
              </div>
              <div key={page} className="flex min-h-0 flex-1 items-center-safe justify-center overflow-auto p-3">
                <SheetPreview url={url} rule={rule} result={result} first={first}
                  onPosition={(position) => setEdited(setRule(plan, page, { ...rule, position }))} />
              </div>
            </div>

            <div className="min-h-0 space-y-4 pb-2 md:overflow-y-auto md:pr-2">
              <div className="rounded-lg border bg-muted/30 p-3">
                <p className="mb-2 font-medium">{exception
                  ? t("preparation.local", { n: page + 1 }) : t(Object.keys(plan.exceptions).length ? "preparation.global" : "preparation.all")}</p>
                <Button variant="outline" size="sm" className="w-full" onClick={() => {
                  const exceptions = { ...plan.exceptions };
                  if (exception) delete exceptions[page];
                  else exceptions[page] = rule;
                  setEdited({ ...plan, exceptions });
                }}>
                  {exception ? t("preparation.revert") : t("preparation.custom", { n: page + 1 })}
                </Button>
                {!!Object.keys(plan.exceptions).length && (
                  <div className="mt-2 flex flex-wrap items-center gap-1 text-xs">
                    {t("preparation.exceptions")}
                    {Object.keys(plan.exceptions).map(Number).map((i) => (
                      <Button key={i} size="xs" variant={page === i ? "default" : "outline"}
                        onClick={() => setPage(i)}>{i + 1}</Button>
                    ))}
                  </div>
                )}
              </div>
              <RuleEditor rule={rule} change={(next) => setEdited(setRule(plan, page, next))} />
              <Button variant="ghost" size="sm" onClick={() => setEdited({ standard: wholePage, exceptions: {} })}>
                <RotateCcw />{t("preparation.reset")}
              </Button>
            </div>
          </div>
        )}
        {needsDiscard && <label className="flex items-start gap-2 rounded border border-amber-500 p-2 text-sm">
          <input className="mt-1" type="checkbox" checked={discard} onChange={(e) => setDiscard(e.target.checked)} />
          {t("preparation.discard")}
        </label>}
        {save.error && <p role="alert" className="text-destructive">{serverMessage(save.error)}</p>}
        <DialogFooter className="flex-row flex-wrap items-center justify-end">
          {data && <div className="mr-auto" role="status">
            <p className="font-medium">{t("preparation.sheets", { count })} → {t("preparation.pages", { count: total })}</p>
            <p className="text-xs text-muted-foreground">{t("preparation.safe")}</p>
          </div>}
          <Button variant="ghost" disabled={save.isPending} onClick={close}>{t("projects.cancel")}</Button>
          <Button variant="outline" disabled={!changed || blocked}
            onClick={() => save.mutate(false)}>{t("preparation.save")}</Button>
          <Button disabled={!data || blocked} onClick={() => save.mutate(true)}>
            <Scissors />{t("files.splitVoices")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
