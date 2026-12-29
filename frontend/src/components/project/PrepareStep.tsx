import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  ArrowRight, ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, Columns2, CopyCheck, File, Loader2,
  RectangleHorizontal, RectangleVertical, RotateCcw, RotateCw, Rows2, Undo2,
} from "lucide-react";
import { toast } from "sonner";
import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { OUTPUT_FORMATS } from "@/lib/constants";
import { groupFilesBySource, preparedTogether } from "@/lib/projectFiles";
import { forgetVoiceAnalyses, voiceFilePath } from "@/lib/queries";
import {
  finishedFormats, maxMargin, paperFormats, rotateRule, ruleForSheet, setRule, sheetFormat, sheetNumbers, wholePage, type PageRule, type Preparation, type PreparationInfo,
} from "@/lib/pdfPreparation";
import type { FileInfo, ProjectSettings } from "@/lib/types";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import PieceBook from "./PieceBook";
import SheetPreview from "./SheetPreview";

const directions = { none: File, horizontal: Rows2, vertical: Columns2 } as const;
const views = ["cut", "together", "result"] as const;
const sides = ["top", "bottom", "left", "right"] as const;

function useFormatName() {
  const { t } = useTranslation();
  return ({ name, orientation }: { name: string; orientation: "portrait" | "landscape" }) =>
    `${name.toUpperCase()} ${t(`preparation.${orientation}`)}`;
}

type Orientation = "portrait" | "landscape";

function OrientationButtons({ value, available, onChange }: {
  value?: Orientation;
  available: Orientation[];
  onChange: (orientation: Orientation) => void;
}) {
  const { t } = useTranslation();
  return (
    <div role="group" aria-label={t("preparation.orientation")} className="grid grid-cols-2 gap-1">
      {(["portrait", "landscape"] as const).map((orientation) => (
        <Button key={orientation} size="sm" variant={orientation === value ? "default" : "outline"}
          aria-pressed={orientation === value} disabled={!available.includes(orientation)}
          onClick={() => onChange(orientation)}>
          {orientation === "portrait" ? <RectangleVertical /> : <RectangleHorizontal />}
          {t(`preparation.${orientation}Format`)}
        </Button>
      ))}
    </div>
  );
}

function RuleEditor({ rule, size, change }: {
  rule: PageRule;
  size: [number, number];
  change: (next: PageRule) => void;
}) {
  const { t } = useTranslation();
  const formats = paperFormats(rule, size);
  const names = [...new Set(formats.map(({ name }) => name))];
  const active = formats.find((format) => format.active);
  const sheet = sheetFormat(rule, size);
  const crop = (name: string, orientation: Orientation) => {
    const fitting = formats.filter((format) => format.name === name);
    const { margins } = fitting.find((format) => format.orientation === orientation) ?? fitting[0];
    change({ ...rule, margins });
  };
  const trimmed = Object.values(rule.margins).some(Boolean);
  const [sliders, setSliders] = useState(trimmed && !active);
  return (
    <>
      <fieldset className="space-y-2">
        <legend className="font-medium">{t("preparation.rotation")}</legend>
        <div className="grid grid-cols-2 gap-1">
          <Button variant="outline" onClick={() => change(rotateRule(rule, false))}><RotateCcw />{t("preparation.left")}</Button>
          <Button variant="outline" onClick={() => change(rotateRule(rule, true))}><RotateCw />{t("preparation.right")}</Button>
        </div>
      </fieldset>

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
        <label className="flex items-start gap-2">
          <Checkbox className="mt-0.5" checked={rule.landscape_only}
            onCheckedChange={(checked) => change({ ...rule, landscape_only: checked })} />
          {t("preparation.landscapeOnly")}
        </label>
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

      <fieldset className="space-y-2 border-t pt-3">
        <legend className="float-left mb-2 w-full font-medium">{t("preparation.trim")}</legend>
        <div className="clear-both flex flex-wrap gap-1">
          <Button size="sm" variant={trimmed ? "outline" : "default"} aria-pressed={!trimmed}
            onClick={() => change({ ...rule, margins: wholePage.margins })}>{t("preparation.wholeSheet")} ({sheet.name.toUpperCase()})</Button>
          {names.map((name) => (
            <Button key={name} size="sm" variant={name === active?.name ? "default" : "outline"} aria-pressed={name === active?.name}
              onClick={() => crop(name, active?.orientation ?? sheet.orientation)}>
              {name.toUpperCase()}
            </Button>
          ))}
        </div>
        <OrientationButtons value={trimmed ? active?.orientation : sheet.orientation}
          available={formats.filter(({ name }) => name === active?.name).map(({ orientation }) => orientation)}
          onChange={(orientation) => { if (active) crop(active.name, orientation); }} />
        {!trimmed && <p className="text-xs text-muted-foreground">{t("preparation.sheetOrientation")}</p>}
        {trimmed && <p className="text-xs text-muted-foreground">{t("preparation.moveFrame")}</p>}
        <details open={sliders} onToggle={(event) => setSliders(event.currentTarget.open)}>
          <summary className="cursor-pointer text-muted-foreground">{t("preparation.margins")}</summary>
          {sides.map((side) => (
            <label key={side} className="mt-3 grid grid-cols-[4rem_1fr_3rem] items-center gap-1 text-xs">
              {t(`preparation.${side}`)}
              <input type="range" className="w-full min-w-0 accent-teal-600" min={0} max={maxMargin(rule, side)} step={0.5}
                value={rule.margins[side]} onChange={(e) => change({
                  ...rule, margins: { ...rule.margins, [side]: e.target.valueAsNumber },
                })} />
              <span className="text-right tabular-nums">{rule.margins[side]} %</span>
            </label>
          ))}
        </details>
      </fieldset>
    </>
  );
}

/** What the finished pages will be. The size only needs a choice if it should differ from the cut. */
function PageSize({ rule, size, outputFormat, percent, change, changePercent }: {
  rule: PageRule;
  size: [number, number];
  outputFormat: string;
  percent: number;
  change: (outputFormat: string) => void;
  changePercent: (percent: number) => void;
}) {
  const { t } = useTranslation();
  const formatName = useFormatName();
  // Projects may still fix the orientation of all pages, which the ZIP step offers.
  const fixed = OUTPUT_FORMATS.find(({ value }) => value === outputFormat && /^A\d /.test(value));
  const items: { value: string; label: string }[] = [
    { value: "Automatic", label: t("preparation.automaticSize") },
    { value: "A4", label: t("preparation.allOn", { size: "A4" }) },
    { value: "A5", label: t("preparation.allOn", { size: "A5" }) },
    ...(fixed ? [{ value: fixed.value, label: t(fixed.label) }] : []),
    { value: "As cropped", label: t("export.asCropped") },
  ];
  const [open, setOpen] = useState(false);
  const finished = [...new Set(finishedFormats(rule, size).map((format) => {
    const [name, orientation] = outputFormat.toLowerCase().split(" ");
    return outputFormat === "Automatic" ? formatName(format)
      : formatName({ name, orientation: (orientation as Orientation | undefined) ?? format.orientation });
  }))].join(", ");
  return (
    <div className="space-y-2 border-t pt-3">
      <div className="flex items-center justify-between gap-2">
        <p><span className="font-medium">{t("preparation.finished")}</span>{" "}
          {outputFormat === "As cropped" ? t("preparation.ownSize") : finished}</p>
        <Button variant="ghost" size="sm" aria-expanded={open} aria-controls="page-size-choice"
          onClick={() => setOpen(!open)}>{t(open ? "preparation.closeSize" : "preparation.changeSize")}</Button>
      </div>
      {open && <div id="page-size-choice" className="space-y-2">
      <label htmlFor="page-size" className="sr-only">{t("preparation.pageSize")}</label>
      <Select id="page-size" value={outputFormat} items={items} onValueChange={(value) => { if (value) change(value); }}>
        <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent>
          {items.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
        </SelectContent>
      </Select>
      <p className="text-xs text-muted-foreground">{t("preparation.pageSizeHint")}</p>
      </div>}
      {outputFormat === "As cropped" ? <p className="text-xs text-muted-foreground">{t("preparation.scaleNeedsSize")}</p> : (
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <label htmlFor="page-scale" className="font-medium">{t("preparation.scale")}</label>
            <span className="ml-auto tabular-nums">{percent} %</span>
            <Button variant="ghost" size="icon-sm" disabled={percent === 100} aria-label={t("preparation.scaleReset")}
              title={t("preparation.scaleReset")} onClick={() => changePercent(100)}><RotateCcw /></Button>
          </div>
          <input id="page-scale" type="range" min={50} max={150} step={1} value={percent}
            className="block w-full accent-teal-600" onChange={(event) => changePercent(event.target.valueAsNumber)} />
          <p className="text-xs text-muted-foreground">{t("preparation.scaleHint")}</p>
        </div>
      )}
    </div>
  );
}

/** Changes are saved by themselves; the last one is sent when the editor closes. */
function Editor({ project, file, others, outputFormat, onOutputFormat, percent, onPercent, onBook }: {
  project: string;
  file: FileInfo;
  others: FileInfo[];
  onBook?: (mode: "pieces" | "numbered") => void;
  outputFormat: string;
  onOutputFormat: (outputFormat: string) => void;
  percent: number;
  onPercent: (percent: number) => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const path = voiceFilePath(project, file.filename);
  const queryKey = ["pdf-preparation", project, file.filename];
  const [page, setPage] = useState(0);
  const [edited, setEdited] = useState<Preparation>();
  const [view, setView] = useState<(typeof views)[number]>("cut");
  const [discard, setDiscard] = useState(false);
  // Going back to all sheets and returning restores what was set for the single sheet.
  const [setAside, setSetAside] = useState<Preparation["exceptions"]>({});
  const { data, error, refetch } = useQuery({
    queryKey,
    queryFn: async () => (await api.get<PreparationInfo>(path + "/preparation")).data,
    staleTime: Infinity, gcTime: 0, retry: false,
  });
  const plan = edited ?? data?.plan;
  const locked = !!data?.has_draft && !discard;

  const revision = useRef<string>(undefined);
  useEffect(() => { revision.current = data?.revision; }, [data?.revision]);
  const unsaved = useRef<Preparation>(undefined);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const { mutate: save, isPending: saving } = useMutation({
    mutationKey: ["prepare", project],
    scope: { id: `prepare-${project}-${file.filename}` }, // One after the other: each save needs the last revision.
    mutationFn: async (next: Preparation) => {
      const response = await api.put<{ revision: string }>(path + "/preparation", {
        revision: revision.current, plan: next, discard_draft: discard,
      });
      revision.current = response.data.revision;
      return response.data.revision;
    },
    onSuccess: (saved, next) => {
      setEdited((current) => current === next ? undefined : current);
      forgetVoiceAnalyses(project, file.filename);
      client.setQueryData<PreparationInfo>(queryKey, (info) => info && { ...info, revision: saved, plan: next, has_draft: false });
      client.invalidateQueries({ queryKey: ["project-files", project] });
    },
    onError: (failure) => {
      toast.error(t("preparation.saveError"), { description: serverMessage(failure) });
      setEdited(undefined);
      setDiscard(false);
      refetch();
    },
  });
  const flush = useCallback(() => {
    clearTimeout(timer.current);
    if (unsaved.current) save(unsaved.current);
    unsaved.current = undefined;
  }, [save]);
  const latestFlush = useRef(flush);
  useEffect(() => { latestFlush.current = flush; }, [flush]);
  useEffect(() => () => latestFlush.current(), []);
  const update = (next: Preparation) => {
    if (locked) return;
    setEdited(next);
    unsaved.current = next;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => latestFlush.current(), 400);
  };

  const applyToAll = useMutation({
    mutationKey: ["prepare", project],
    mutationFn: async ({ standard }: Preparation) => {
      const skipped: string[] = [];
      for (const { filename } of others) {
        const target = voiceFilePath(project, filename) + "/preparation";
        const { data: info } = await api.get<PreparationInfo>(target);
        if (info.has_draft) skipped.push(filename);
        else await api.put(target, { revision: info.revision, plan: { ...info.plan, standard } });
      }
      return skipped;
    },
    onSuccess: (skipped) => skipped.length
      ? toast.warning(t("preparation.appliedExcept", { files: skipped.join(", ") }))
      : toast.success(t("preparation.applied", { count: others.length })),
    onError: (failure) => toast.error(t("preparation.saveError"), { description: serverMessage(failure) }),
    onSettled: () => {
      forgetVoiceAnalyses(project);
      client.invalidateQueries({ queryKey: ["project-files", project] });
    },
  });

  if (error) return <p role="alert">{serverMessage(error)}</p>;
  if (!data || !plan) return <Loader2 className="mx-auto my-10 animate-spin" />;

  const count = data.page_count;
  const sheets = Array.from({ length: count }, (_, index) => ({
    value: index,
    label: t("preparation.index", { n: index + 1, total: count }) + (plan.exceptions[index] ? " •" : ""),
  }));
  const { first, total } = sheetNumbers(plan, data.sizes, page);
  // Sheets with settings of their own are not part of the common view.
  const separate = Object.keys(plan.exceptions);
  const common = data.sizes.findIndex((_, index) => !plan.exceptions[index]);
  const together = view === "together" && common >= 0;
  const shown = together ? common : page;
  const exception = plan.exceptions[shown];
  const rule = exception ?? plan.standard;
  const url = together
    ? `${API_BASE_URL}${path}/sheet-overlay?rotation=${rule.rotation}${separate.map((index) => `&without=${index}`).join("")}`
    : `${API_BASE_URL}${path}/voice-preview/${page}?region=original&rotation=${rule.rotation}`;

  return (
    <div className="space-y-3">
      {data.has_draft && (
        <label className="flex items-start gap-2 rounded-lg border border-amber-500 p-3 text-sm">
          <Checkbox className="mt-0.5" checked={discard} onCheckedChange={setDiscard} />
          {t("preparation.discard")}
        </label>
      )}
      {onBook && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm">
          <p className="max-w-2xl">{t(data.book_drafts?.length ? "book.resumeHint" : file.split_source ? "book.replace" : "book.offer")}</p>
          <Button variant="outline" onClick={() => onBook("numbered")} disabled={saving || applyToAll.isPending || !!edited}>
            <File />{t("book.church")}
          </Button>
          <Button variant="outline" onClick={() => onBook("pieces")} disabled={saving || applyToAll.isPending || !!edited}>
            <Rows2 />{t(data.book_drafts?.includes("pieces") ? "book.resume" : file.split_source ? "book.reopen" : "book.detect")}
          </Button>
        </div>
      )}
      {!onBook && file.split_source && <p className="rounded-lg border border-amber-500 p-3 text-sm">{t("preparation.alreadySplit")}</p>}
      <div className="grid gap-4 max-md:auto-rows-max md:grid-cols-[minmax(0,1fr)_21rem]">
        <div className="flex min-h-0 flex-col overflow-hidden rounded-lg border bg-muted/50">
          <div className="flex flex-wrap items-center justify-between gap-1 border-b bg-background p-2">
            {together ? (
              <span className="px-2 text-sm">{t("preparation.sheets", { count: count - separate.length })}</span>
            ) : (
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
            )}
            <div className="flex rounded-lg bg-muted p-0.5">
              {views.filter((name) => name !== "together" || (count - separate.length > 1)).map((name) => (
                <Button key={name} variant={view === name ? "outline" : "ghost"} size="sm"
                  aria-pressed={view === name} onClick={() => setView(name)}>
                  {t(`preparation.${name}`)}
                </Button>
              ))}
            </div>
          </div>
          <div key={url} className="flex min-h-0 flex-1 items-center-safe justify-center overflow-auto p-3">
            <SheetPreview url={url} rule={ruleForSheet(rule, data.sizes[shown])} result={view === "result"}
              outputFormat={outputFormat} percent={percent} size={data.sizes[shown]}
              first={together ? undefined : first} onPosition={(position) => update(setRule(plan, shown, { ...rule, position }))}
              onMove={(margins) => update(setRule(plan, shown, { ...rule, margins }))} />
          </div>
        </div>

        <div className="min-w-0 space-y-4 text-sm">
          <fieldset disabled={locked} className="min-w-0 space-y-4 disabled:opacity-50">
            {count > 1 && <div className="rounded-lg border bg-muted/30 p-3">
              <p id="applies-to" className="mb-2 font-medium">{t("preparation.appliesTo")}</p>
              <div role="group" aria-labelledby="applies-to" className="grid grid-cols-2 gap-1">
                {[false, true].map((single) => (
                  <Button key={String(single)} size="sm" variant={single === !!exception ? "default" : "outline"}
                    aria-pressed={single === !!exception} disabled={single && together} onClick={() => {
                      if (single === !!exception) return;
                      const exceptions = { ...plan.exceptions };
                      if (single) exceptions[page] = setAside[page] ?? rule;
                      else {
                        setSetAside({ ...setAside, [page]: exceptions[page] });
                        delete exceptions[page];
                      }
                      update({ ...plan, exceptions });
                    }}>
                    {t(single ? "preparation.thisSheet" : "preparation.allSheets")}
                  </Button>
                ))}
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                {t(exception ? "preparation.local" : separate.length ? "preparation.global" : "preparation.all", { n: page + 1 })}
              </p>
              {!!Object.keys(plan.exceptions).length && (
                <div className="mt-2 flex flex-wrap items-center gap-1 text-xs">
                  {t("preparation.exceptions")}
                  {Object.keys(plan.exceptions).map(Number).map((i) => (
                    <Button key={i} size="xs" variant={!together && page === i ? "default" : "outline"}
                      onClick={() => { setPage(i); if (together) setView("cut"); }}>{i + 1}</Button>
                  ))}
                </div>
              )}
            </div>}
            <RuleEditor rule={rule} size={data.sizes[shown]} change={(next) => update(setRule(plan, shown, next))} />
          </fieldset>
          {/* Not part of the plan of this PDF, so a review draft does not lock it. */}
          <PageSize rule={rule} size={data.sizes[shown]} outputFormat={outputFormat} change={onOutputFormat}
            percent={percent} changePercent={(next) => { onPercent(next); setView("result"); }} />
          <fieldset disabled={locked} className="min-w-0 space-y-4 disabled:opacity-50">
            <Button variant="ghost" size="sm" onClick={() => update({ standard: wholePage, exceptions: {} })}>
              <Undo2 />{t("preparation.reset")}
            </Button>
            {others.length > 0 && (
              <Button variant="outline" className="h-auto w-full whitespace-normal" disabled={applyToAll.isPending}
                onClick={() => applyToAll.mutate(plan)}>
                <CopyCheck />{t("preparation.applyToAll", { count: others.length })}
              </Button>
            )}
          </fieldset>
        </div>
      </div>
      <p className="text-sm text-muted-foreground" role="status">
        {t("preparation.sheets", { count })} → {t("preparation.pages", { count: total })}
        {" · "}{t(saving ? "preparation.saving" : "preparation.safe")}
      </p>
    </div>
  );
}

/** Rotation, cut and margins of every PDF, before its voices are recognized and processed. */
export default function PrepareStep({ project, files, selected, onSelect, settings, onSettingsChange, continueLabel, onContinue }: {
  project: string;
  files: FileInfo[];
  selected: string | null;
  onSelect: (filename: string) => void;
  settings: ProjectSettings;
  onSettingsChange: (updates: Partial<ProjectSettings>) => void;
  continueLabel?: string;
  onContinue: () => void;
}) {
  const { t } = useTranslation();
  const [book, setBook] = useState<"pieces" | "numbered" | null>(null);
  const listed = groupFilesBySource(files);
  const file = files.find(({ filename }) => filename === selected) ?? listed[0]?.file;
  if (!file) return null;
  if (book) return <PieceBook key={file.filename} project={project} file={file}
    numbered={book === "numbered"} onBack={() => setBook(null)} onDone={() => { setBook(null); onContinue(); }} />;

  const items = listed.map(({ file: { filename }, nested }) => ({ value: filename, label: (nested ? "– " : "") + filename }));
  // Older versions had one rotation, cut and crop for the whole project.
  const former = [
    settings.rotation % 360 !== 0 && t("preparation.formerRotation"),
    settings.do_split && t("preparation.formerSplit"),
    (settings.crop_w < 100 || settings.crop_h < 100) && t("preparation.formerCrop"),
  ].filter(Boolean);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {items.length === 1 ? <p className="font-medium wrap-anywhere">{file.filename}</p> : <Select value={file.filename} items={items} onValueChange={(name) => { if (name) onSelect(name); }}>
          <SelectTrigger className="max-w-full min-w-0" aria-label={t("preparation.file")}><SelectValue /></SelectTrigger>
          <SelectContent>
            {items.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
          </SelectContent>
        </Select>}
        <Button className="ml-auto" onClick={onContinue}>{continueLabel ?? t("preparation.continue")}<ArrowRight /></Button>
      </div>
      <p className="text-sm text-muted-foreground">{t("preparation.optional")}</p>
      {former.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500 p-3 text-sm">
          <p>{t("preparation.former", { settings: former.join(", ") })}</p>
          <Button variant="outline" size="sm" onClick={() => onSettingsChange({
            rotation: 0, do_split: false, crop_x: 0, crop_y: 0, crop_w: 100, crop_h: 100,
          })}>{t("preparation.removeFormer")}</Button>
        </div>
      )}
      <Editor key={file.filename} project={project} file={file} others={preparedTogether(files, file)}
        onBook={settings.workflow === "pieces" && !file.source ? setBook : undefined}
        outputFormat={settings.output_format || "Automatic"}
        percent={settings.page_scale ?? 100}
        onPercent={(page_scale) => onSettingsChange({ page_scale })}
        onOutputFormat={(output_format) => onSettingsChange({
          output_format,
          // Only pages that are drawn again can change their size.
          ...(settings.workflow === "pieces" && { process_pages: output_format !== "As cropped" }),
        })} />
    </div>
  );
}
