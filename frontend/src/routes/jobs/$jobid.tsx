import RememberTerm from "@/components/RememberTerm";
import ScoreExportDialog from "@/components/jobs/ScoreExportDialog";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import { createFileRoute } from "@tanstack/react-router";
import {
  Download,
  Loader2,
  Save,
} from "lucide-react";
import { useEffect, useState } from "react";
import {
  jobDetailsQueryOptions,
  jobResultsQueryOptions,
  mappingsQueryOptions,
  jobLanguageMutationOptions,
  jobResultsMutationOptions,
} from "../../lib/queries";
import { Input } from "@/components/ui/input";
import { JobResult } from "@/lib/types";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { LoadingActivity } from "@/components/LoadingActivity";
import { queryClient } from "@/main";
import { toast } from "sonner";
import { KEYS, VOICES } from "@/lib/constants";
import { useTranslation } from "react-i18next";
import { API_BASE_URL } from "@/lib/api";
import { Slider } from "@/components/ui/slider";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";

export const Route = createFileRoute("/jobs/$jobid")({
  component: RouteComponent,
  loader: async ({ params: { jobid }, context: { queryClient } }) => {
    return {
      jobDetails: await queryClient.ensureQueryData(
        jobDetailsQueryOptions(jobid),
      ),
      jobResults: await queryClient.ensureQueryData(
        jobResultsQueryOptions(jobid),
      ),
      mappings: await queryClient.ensureQueryData(mappingsQueryOptions()),
    };
  },
  staticData: {
    title: "Job Details",
    getDynamicTitle: ({ loaderData: { jobDetails } }) =>
      `${jobDetails.project}`,
  },
});

function RouteComponent() {
  const { jobid } = Route.useParams();
  return <JobEditor key={jobid} jobid={jobid} />;
}

function hasInstrument(result: JobResult) {
  return !["", "unknown", "unknown_instrument"].includes(result.instrument.trim().toLowerCase());
}

// An imported part whose embedded text, metadata, filename or folder agree in at least
// two places, without any conflict, needs no extra confirmation. Exact copies stay open.
function agreedByEvidence(result: JobResult) {
  return (result.evidence?.length ?? 0) >= 2 && !result.duplicate_of
    && !["ocr", "conflict", undefined].includes(result.assignment_source);
}

function needsReview(result: JobResult) {
  return !result.excluded && (!hasInstrument(result) ||
    !(result.reviewed ?? (result.assignment_source === "confirmed" || agreedByEvidence(result))));
}

function JobEditor({ jobid }: { jobid: string }) {
  const { data: jobDetails, isLoading: isLoadingJobDetails } = useSuspenseQuery(
    jobDetailsQueryOptions(jobid),
  );
  const { data: jobResults, isLoading: isLoadingJobResults } = useSuspenseQuery(
    jobResultsQueryOptions(jobid),
  );
  const { data: mappings, isLoading: isLoadingMappings } = useSuspenseQuery(
    mappingsQueryOptions(),
  );

  const [topPlacement, setTopPlacement] = useState<number>(0);
  const [leftPlacement, setLeftPlacement] = useState<number>(0);

  const [edits, setEdits] = useState<JobResult[] | null>(null);
  const results = edits ?? jobResults;
  const [onlyOpen, setOnlyOpen] = useState(false);
  // Unsaved corrections would be lost with the tab; the browser asks first.
  useEffect(() => {
    if (!edits) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [edits]);
  const openCount = results.filter(needsReview).length;
  const duplicates = results.filter((part) => part.duplicate_of).length;
  const pages = results.reduce((total, part) => total + (part.page_count ?? 0), 0);
  const mutateJobLanguage = useMutation(jobLanguageMutationOptions());
  const mutateJobResults = useMutation(jobResultsMutationOptions());

  const instrumentsList = Array.from(
    new Set(
      mappings
        .map((m) => m[jobDetails.target_language])
        .filter(Boolean)
        .sort() as string[],
    ),
  );

  const [selectedResult, setSelectedResult] = useState<JobResult | null>(null);
  const { t } = useTranslation();

  const changeLanguage = (newLang: string) => {
    mutateJobLanguage.mutate({ newLang, jobId: jobid }, { onSuccess: () => setEdits(null) });
  };

  const showLoader =
    isLoadingJobDetails ||
    isLoadingJobResults ||
    isLoadingMappings ||
    mutateJobLanguage.isPending ||
    mutateJobResults.isPending;

  const updatePart = (index: number, changes: Partial<JobResult>) => {
    setEdits((prev) => (prev ?? jobResults).map((part, i) =>
      i === index ? { ...part, ...changes } : part,
    ));
  };

  const downloadUrl = (result: JobResult) => {
    const instrument = [result.instrument, result.voice, result.key].filter(Boolean).join(" ");
    const params = new URLSearchParams({ temp_file: result.temp_file, instrument });
    return `${API_BASE_URL}/jobs/${jobid}/download_single?${params}`;
  };

  return (
    <div className="flex flex-col gap-2 h-[calc(100vh-96px)]">
      <LoadingActivity showLoader={showLoader} />
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-bold">
          {t("jobDetail.assignInstruments")}
        </h1>
        <div className="flex flex-col md:flex-row gap-4">
          <FieldGroup className="w-full md:w-1/2">
            <Field orientation="horizontal">
              <FieldContent>
                <FieldLabel htmlFor="output-language">
                  {t("jobDetail.outputLanguage")}
                </FieldLabel>
                <FieldDescription>
                  {t("jobDetail.outputLanguageDesc")}
                </FieldDescription>
              </FieldContent>
              <Select
                disabled={!!edits}
                id="output-language"
                value={jobDetails.target_language}
                onValueChange={(value) => value && changeLanguage(value)}
              >
                <SelectTrigger>
                  <SelectValue placeholder={t("jobDetail.selectLanguage")} />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectLabel>{t("jobDetail.languages")}</SelectLabel>
                    <SelectItem value="Deutsch">
                      {t("jobDetail.german")}
                    </SelectItem>
                    <SelectItem value="English">
                      {t("jobDetail.english")}
                    </SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </FieldGroup>
          <div className="flex flex-col gap-4 w-full md:w-1/2">
            <div>
              <h2 className="font-medium text-sm">
                {t("jobDetail.previewSettings")}
              </h2>
              <p className="text-sm text-muted-foreground">
                {t("jobDetail.previewSettingsDesc")}
              </p>
            </div>
            <div className="grid md:grid-cols-2 gap-4">
              <div className="grid w-full gap-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-sm">
                    {t("jobDetail.topPlacement")}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {topPlacement}px
                  </span>
                </div>
                <Slider
                  value={topPlacement}
                  onValueChange={(value) => setTopPlacement(value as number)}
                  step={1}
                  min={0}
                  max={300}
                />
              </div>
              <div className="grid w-full gap-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-sm">
                    {t("jobDetail.leftPlacement")}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {leftPlacement}px
                  </span>
                </div>
                <Slider
                  value={leftPlacement}
                  onValueChange={(value) => setLeftPlacement(value as number)}
                  step={1}
                  min={0}
                  max={300}
                />
              </div>
            </div>
          </div>
        </div>
        <div className="flex gap-2 items-center flex-wrap justify-end">
          <span className="mr-auto text-sm">
            {t("review.summary", { pages: pages || "–", parts: results.length, duplicates })}
          </span>
          <Label>
            <Checkbox checked={onlyOpen} onCheckedChange={(value) => setOnlyOpen(value === true)} />
            {t("voiceSplit.onlyOpen", { count: openCount })}
          </Label>
          <Button
            variant="outline"
            size="lg"
            onClick={() => mutateJobResults.mutate({ jobId: jobid, results }, { onSuccess: () => setEdits(null) })}
            disabled={mutateJobResults.isPending}
          >
            {mutateJobResults.isPending ? (
              <Loader2 className="animate-spin" />
            ) : (
              <Save />
            )}
            {t("jobDetail.save")}
          </Button>
          <ScoreExportDialog
            jobId={jobid}
            results={results}
            onInclude={(index, include) => updatePart(index, { excluded: !include })}
            onComplete={(saved) => {
              queryClient.setQueryData(["jobs", jobid, "results"], saved);
              setEdits(null);
              queryClient.invalidateQueries({ queryKey: ["jobs"], refetchType: "all" });
              toast.success(t("jobDetail.finalized"));
            }}
          />
          {jobDetails.status === "completed" && jobDetails.result_file && (
            <Button
              size="lg"
              variant="outline"
              nativeButton={false}
              render={
                <a
                  href={`${API_BASE_URL}/exports/${jobDetails.result_file}`}
                  download
                />
              }
            >
              <Download />
              {t("jobDetail.downloadZip")}
            </Button>
          )}
        </div>

      </div>
      {Object.entries({ instrument: instrumentsList, voice: VOICES, key: KEYS }).map(([field, items]) => (
        <datalist id={`parts-${field}`} key={field}>
          {items.filter(Boolean).map((value) => <option key={value} value={value} />)}
        </datalist>
      ))}
      <ScrollArea className="flex-1 grow min-h-90 w-full">
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 3xl:grid-cols-5 gap-4">
          {onlyOpen && !openCount && <p>{t("voiceSplit.noOpen")}</p>}
          {results.map((r, idx) => onlyOpen && !needsReview(r) ? null : (
            <Card className="pt-0" key={r.temp_file}>
              <div className="w-full h-40 overflow-hidden border cursor-zoom-in hover:opacity-80 relative">
                <img
                  src={`${API_BASE_URL}/exports/${jobid}/${r.temp_file.replace(".pdf", "_thumb.jpg")}`}
                  className="absolute max-w-none"
                  onClick={() => setSelectedResult(r)}
                  style={{
                    width: "800px",
                    top: `-${topPlacement}px`,
                    left: `-${leftPlacement}px`,
                  }}
                />
              </div>
              <CardHeader>
                <CardDescription>
                  {t("scoreExport.sourceFile")}
                </CardDescription>
                <CardTitle
                  className="text-xs truncate"
                  title={r.original_filename}
                >
                  {r.original_filename}
                </CardTitle>
                {r.zip_path && <p className="break-all text-xs">{r.archive} / {r.zip_path}</p>}
                <p className={needsReview(r) ? "text-sm text-amber-700" : "text-sm text-muted-foreground"}>
                  {r.excluded ? t("review.excluded") : needsReview(r) ? t("review.check") : t("review.checked")}
                  {" · "}{t(`review.origin.${r.assignment_source || "ocr"}`)}
                </p>
                {r.evidence?.map(({ origin, label }) => (
                  <p className="text-xs" key={origin}>{t(`review.origin.${origin}`)} · {label}</p>
                ))}
                {r.duplicate_of && <p className="text-sm font-medium">
                  {t("review.duplicate", { file: r.duplicate_of })}
                </p>}
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  {(["instrument", "voice", "key", "clef"] as const).map((field) => (
                    <label key={field} className="text-xs">
                      {t(`voiceSplit.fields.${field}`)}
                      <Input
                        list={field === "clef" ? undefined : `parts-${field}`}
                        value={r[field] ?? ""}
                        onChange={(event) => updatePart(idx, { [field]: event.target.value, reviewed: false })}
                      />
                    </label>
                  ))}
                </div>
                {instrumentsList.includes(r.instrument) && (
                  <RememberTerm language={jobDetails.target_language} instrument={r.instrument}
                    hint={r.raw_ocr || r.label_text || ""} />
                )}
                <Label className="flex gap-2">
                  <Checkbox checked={!r.excluded}
                    onCheckedChange={(checked) => updatePart(idx, { excluded: checked !== true })} />
                  {t("review.include")}
                </Label>
                <Button variant="outline" size="sm" disabled={!hasInstrument(r) || r.excluded}
                  onClick={() => updatePart(idx, { reviewed: needsReview(r) })}>
                  {t(needsReview(r) ? "voiceSplit.markReviewed" : "voiceSplit.reopenReview")}
                </Button>
              </CardContent>
              <CardFooter>
                <Button
                  variant="outline"
                  nativeButton={false}
                  className="w-full"
                  render={
                    <a
                      href={downloadUrl(r)}
                      download
                    />
                  }
                >
                  <Download />
                  {t("jobDetail.downloadSingleVoice")}
                </Button>
              </CardFooter>
            </Card>
          ))}
        </div>
      </ScrollArea>
      <Sheet
        open={selectedResult !== null}
        onOpenChange={(open) => {
          if (!open) setSelectedResult(null);
        }}
      >
        <SheetContent className="min-w-full md:min-w-3/4 lg:min-w-1/2">
          <SheetHeader>
            <SheetTitle>{t("jobDetail.previewOcr")}</SheetTitle>
            <SheetDescription>{selectedResult?.raw_ocr || ""}</SheetDescription>
          </SheetHeader>
          <div className="px-4 overflow-y-auto flex flex-col gap-2">
            <img
              src={`${API_BASE_URL}/exports/${jobid}/${selectedResult?.temp_file.replace(".pdf", "_thumb.jpg")}`}
              alt="Ausschnitt"
            />
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
