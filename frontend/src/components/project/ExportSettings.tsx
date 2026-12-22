import { useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, serverMessage } from "@/lib/api";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
  CardTitle,
} from "../ui/card";
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldTitle,
} from "../ui/field";
import { Checkbox } from "../ui/checkbox";
import { Slider } from "../ui/slider";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../ui/select";
import { Alert, AlertDescription, AlertTitle } from "../ui/alert";
import { InfoIcon } from "lucide-react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { OUTPUT_FORMATS } from "@/lib/constants";

export default function ExportSettings({
  project,
  crop,
  rotation,
  doSplit,
  autoDeskew,
  autoEnhance,
  removeWhitePages,
  autoTightCrop,
  jpegQuality,
  targetLang,
  outputFormat,
  onAutoDeskewChange,
  onAutoEnhanceChange,
  onRemoveWhitePagesChange,
  onAutoTightCropChange,
  onJpegQualityChange,
  onTargetLangChange,
  onOutputFormatChange,
  onExportStarted,
}: {
  project: string;
  crop: { x: number; y: number; width: number; height: number };
  rotation: number;
  doSplit: boolean;
  autoDeskew: boolean;
  autoEnhance: boolean;
  removeWhitePages: boolean;
  autoTightCrop: boolean;
  jpegQuality: number;
  targetLang: string;
  outputFormat: string;
  onAutoDeskewChange: (v: boolean) => void;
  onAutoEnhanceChange: (v: boolean) => void;
  onRemoveWhitePagesChange: (v: boolean) => void;
  onAutoTightCropChange: (v: boolean) => void;
  onJpegQualityChange: (v: number) => void;
  onTargetLangChange: (v: string) => void;
  onOutputFormatChange: (v: string) => void;
  onExportStarted: (jobId: string) => void;
}) {
  const queryClient = useQueryClient();
  const { t } = useTranslation();

  const preparing = useIsMutating({ mutationKey: ["prepare", project] }) > 0;
  const exportMutation = useMutation({
    mutationFn: async () => {
      return api.post<{ job_id: string }>(`/projects/${encodeURIComponent(project)}/export`, {
        rotation,
        do_split: doSplit,
        crop,
        target_language: targetLang,
        output_format: outputFormat,
        auto_deskew: autoDeskew,
        auto_enhance: autoEnhance,
        remove_white_pages: removeWhitePages,
        auto_tight_crop: autoTightCrop,
        jpeg_quality: jpegQuality,
      });
    },
    onSuccess: ({ data }) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      onExportStarted(data.job_id);
    },
    onError: (error) => {
      toast.error(t("export.error"), {
        description: serverMessage(error),
        duration: 5000,
      });
    },
  });

  const translated_output_format = OUTPUT_FORMATS.map((f) => ({
    ...f,
    label: t(f.label),
  }));

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>{t("export.title")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="grid gap-6 md:grid-cols-2 md:gap-8">
            <Field orientation="horizontal">
              <Checkbox
                id="auto-deskew"
                name="auto-deskew"
                checked={autoDeskew}
                onCheckedChange={(v) => onAutoDeskewChange(!!v)}
              />

              <FieldContent>
                <FieldTitle>{t("export.deskew")}</FieldTitle>
                <FieldDescription>{t("export.deskewDesc")}</FieldDescription>
              </FieldContent>
            </Field>
            <Field orientation="horizontal">
              <Checkbox
                id="auto-enhance"
                name="auto-enhance"
                checked={autoEnhance}
                onCheckedChange={(v) => onAutoEnhanceChange(!!v)}
              />

              <FieldContent>
                <FieldTitle>{t("export.contrast")}</FieldTitle>
                <FieldDescription>{t("export.contrastDesc")}</FieldDescription>
              </FieldContent>
            </Field>
            <Field orientation="horizontal">
              <Checkbox
                id="remove-white-pages"
                name="remove-white-pages"
                checked={removeWhitePages}
                onCheckedChange={(v) => onRemoveWhitePagesChange(!!v)}
              />

              <FieldContent>
                <FieldTitle>{t("export.removeWhitePages")}</FieldTitle>
                <FieldDescription>
                  {t("export.removeWhitePagesDesc")}
                </FieldDescription>
              </FieldContent>
            </Field>
            <Field orientation="horizontal">
              <Checkbox
                id="auto-tight-crop"
                name="auto-tight-crop"
                checked={autoTightCrop}
                onCheckedChange={(v) => onAutoTightCropChange(!!v)}
              />

              <FieldContent>
                <FieldTitle>{t("export.autoTightCrop")}</FieldTitle>
                <FieldDescription>
                  {t("export.autoTightCropDesc")}
                </FieldDescription>
              </FieldContent>
            </Field>
            <div className="flex w-full flex-col gap-4">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">
                  {t("export.quality")}
                </span>
                <span className="text-sm text-muted-foreground font-semibold">
                  {jpegQuality}%
                </span>
              </div>
              <Slider
                value={jpegQuality}
                onValueChange={(value) => onJpegQualityChange(value as number)}
                min={30}
                max={100}
              />
            </div>

            <Field>
              <FieldLabel htmlFor="output-format">
                {t("export.outputFormat")}
              </FieldLabel>
              <Select
                items={translated_output_format}
                id="output-format"
                onValueChange={(value) => {
                  if (value) onOutputFormatChange(value);
                }}
                value={outputFormat}
              >
                <SelectTrigger>
                  <SelectValue placeholder={t("export.selectOutputFormat")} />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {translated_output_format.map((format) => (
                      <SelectItem
                        key={format.value}
                        value={format.value}
                      >
                        {format.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>

            <Field>
              <FieldLabel htmlFor="ocr-language">
                {t("export.ocrLanguage")}
              </FieldLabel>
              <Select
                id="ocr-language"
                items={{ Deutsch: t("export.german"), English: t("export.english") }}
                onValueChange={(value) => {
                  if (value) onTargetLangChange(value);
                }}
                value={targetLang}
              >
                <SelectTrigger>
                  <SelectValue placeholder={t("export.selectLanguage")} />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="Deutsch">
                      {t("export.german")}
                    </SelectItem>
                    <SelectItem value="English">
                      {t("export.english")}
                    </SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          </div>
          <Alert>
            <InfoIcon />
            <AlertTitle>{t("export.bgNote")}</AlertTitle>
            <AlertDescription>{t("export.bgNoteDesc")}</AlertDescription>
          </Alert>
        </CardContent>
        <CardFooter>
          <Button
            size="lg"
            className="ml-auto px-5"
            onClick={() => exportMutation.mutate()}
            disabled={exportMutation.isPending || preparing}
          >
            {exportMutation.isPending
              ? t("export.starting")
              : t("export.startProcessing")}
          </Button>
        </CardFooter>
      </Card>
    </div>
  );
}
