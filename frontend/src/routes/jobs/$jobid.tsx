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
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox";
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

  const [results, setResults] = useState(jobResults);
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
  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const { t } = useTranslation();

  const changeLanguage = async (newLang: string) => {
    mutateJobLanguage.mutate({ newLang, jobId: jobid });
  };

  const showLoader =
    isLoadingJobDetails ||
    isLoadingJobResults ||
    isLoadingMappings ||
    mutateJobLanguage.isPending ||
    mutateJobResults.isPending;

  const handleAssignment = (
    index: number,
    field: "instrument" | "voice" | "key" | "clef",
    val: string,
  ) => {
    setResults((prev) => {
      const copy = [...prev];
      copy[index] = { ...copy[index], [field]: val };
      return copy;
    });
  };

  const downloadUrl = (result: JobResult) => {
    const instrument = [result.instrument, result.voice, result.key].filter(Boolean).join(" ");
    const params = new URLSearchParams({ temp_file: result.temp_file, instrument });
    return `${API_BASE_URL}/jobs/${jobid}/download_single?${params}`;
  };

  useEffect(() => {
    setIsPreviewOpen(selectedResult !== null);
  }, [selectedResult]);

  useEffect(() => {
    setResults(jobResults);
  }, [jobResults]);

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
        <div className="flex gap-2 justify-end">
          <Button
            variant="outline"
            size="lg"
            onClick={() => mutateJobResults.mutate({ jobId: jobid, results })}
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
            onComplete={() => {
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
      <ScrollArea className="flex-1 grow min-h-90 w-full">
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 3xl:grid-cols-5 gap-4">
          {results.map((r, idx) => (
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
                <span
                  className={
                    r.assignment_source === "confirmed"
                      ? "text-xs text-muted-foreground"
                      : "text-xs text-destructive"
                  }
                >
                  {r.assignment_source === "confirmed"
                    ? t("jobDetail.assignmentConfirmed")
                    : t("jobDetail.assignmentOcr")}
                </span>
              </CardHeader>
              <CardContent>
                <div className="grid-cols-[minmax(100px,1fr)_90px_80px] grid gap-2">
                  <Combobox
                    items={instrumentsList}
                    value={
                      instrumentsList.includes(r.instrument) ? r.instrument : ""
                    }
                    onValueChange={(value) => {
                      if (value !== null) {
                        handleAssignment(idx, "instrument", value);
                      }
                    }}
                  >
                    <ComboboxInput
                      placeholder={t("jobDetail.selectInstrument")}
                      className="w-full"
                    />
                    <ComboboxContent className="min-w-50">
                      <ComboboxEmpty>
                        {t("jobDetail.noInstrument")}
                      </ComboboxEmpty>
                      <ComboboxList>
                        {(item) => (
                          <ComboboxItem
                            key={item}
                            value={item}
                          >
                            {item}
                          </ComboboxItem>
                        )}
                      </ComboboxList>
                    </ComboboxContent>
                  </Combobox>

                  <Select
                    items={VOICES.map((v) => ({ value: v, label: v }))}
                    value={r.voice || ""}
                    onValueChange={(value) => {
                      if (value !== null) {
                        handleAssignment(idx, "voice", value);
                      }
                    }}
                  >
                    <SelectTrigger className="w-full text-xs">
                      <SelectValue placeholder={t("jobDetail.voice")} />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectLabel>{t("jobDetail.voice")}</SelectLabel>
                        {VOICES.map((item) => (
                          <SelectItem
                            key={item === "" ? "none" : item}
                            value={item}
                          >
                            {item === "" ? t("jobDetail.none") : item}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>

                  <Select
                    items={KEYS.map((v) => ({ value: v, label: v }))}
                    value={r.key || ""}
                    onValueChange={(value) => {
                      if (value !== null) handleAssignment(idx, "key", value);
                    }}
                  >
                    <SelectTrigger className="w-full text-xs">
                      <SelectValue placeholder={t("jobDetail.key")} />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectLabel>{t("jobDetail.key")}</SelectLabel>
                        {KEYS.map((item) => (
                          <SelectItem
                            key={item === "" ? "none" : item}
                            value={item}
                          >
                            {item === "" ? t("jobDetail.none") : item}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>

                  <Input
                    value={r.instrument || ""}
                    onChange={(e) =>
                      handleAssignment(idx, "instrument", e.target.value)
                    }
                  />
                  <Input
                    value={r.voice || ""}
                    onChange={(e) =>
                      handleAssignment(idx, "voice", e.target.value)
                    }
                  />
                  <Input
                    value={r.key || ""}
                    onChange={(e) =>
                      handleAssignment(idx, "key", e.target.value)
                    }
                  />
                </div>
                <Input
                  aria-label={t("scoreExport.clef")}
                  placeholder={t("scoreExport.clef")}
                  value={r.clef || ""}
                  onChange={(event) => handleAssignment(idx, "clef", event.target.value)}
                  className="mt-2"
                />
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
        open={isPreviewOpen}
        onOpenChange={() => {
          setIsPreviewOpen(false);
        }}
        onOpenChangeComplete={(open) => {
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
