import { useTranslation } from "react-i18next";
import { OUTPUT_FORMATS } from "@/lib/constants";
import type { ProjectSettings } from "@/lib/types";
import { Checkbox } from "../ui/checkbox";
import { Field, FieldContent, FieldDescription, FieldLabel, FieldTitle } from "../ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "../ui/select";
import { Slider } from "../ui/slider";

/** How the finished pages look. */
export default function ProcessingOptions({ settings, onChange }: {
  settings: ProjectSettings;
  onChange: (updates: Partial<ProjectSettings>) => void;
}) {
  const { t } = useTranslation();
  const formats = OUTPUT_FORMATS.map((format) => ({ ...format, label: t(format.label) }));
  return (
    <div className="grid gap-6 md:grid-cols-2 md:gap-8">
      <Field orientation="horizontal">
        <Checkbox
          id="auto-deskew"
          name="auto-deskew"
          checked={settings.auto_deskew ?? true}
          onCheckedChange={(v) => onChange({ auto_deskew: !!v })}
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
          checked={settings.auto_enhance ?? true}
          onCheckedChange={(v) => onChange({ auto_enhance: !!v })}
        />

        <FieldContent>
          <FieldTitle>{t("export.contrast")}</FieldTitle>
          <FieldDescription>{t("export.contrastDesc")}</FieldDescription>
        </FieldContent>
      </Field>
      <Field orientation="horizontal">
        <Checkbox
          id="clean-scans"
          name="clean-scans"
          checked={settings.clean_scans ?? false}
          onCheckedChange={(v) => onChange({ clean_scans: !!v })}
        />

        <FieldContent>
          <FieldTitle>{t("export.cleanScans")}</FieldTitle>
          <FieldDescription>{t("export.cleanScansDesc")}</FieldDescription>
        </FieldContent>
      </Field>
      <Field orientation="horizontal">
        <Checkbox
          id="remove-white-pages"
          name="remove-white-pages"
          checked={settings.remove_white_pages ?? false}
          onCheckedChange={(v) => onChange({ remove_white_pages: !!v })}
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
          checked={settings.auto_tight_crop ?? false}
          onCheckedChange={(v) => onChange({ auto_tight_crop: !!v })}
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
            {settings.jpeg_quality ?? 70}%
          </span>
        </div>
        <Slider
          value={settings.jpeg_quality ?? 70}
          onValueChange={(value) => onChange({ jpeg_quality: value as number })}
          min={30}
          max={100}
        />
      </div>

      <Field>
        <FieldLabel htmlFor="output-format">
          {t("export.outputFormat")}
        </FieldLabel>
        <Select
          items={formats}
          id="output-format"
          onValueChange={(value) => {
            if (value) onChange({ output_format: value });
          }}
          value={settings.output_format || "Automatic"}
        >
          <SelectTrigger>
            <SelectValue placeholder={t("export.selectOutputFormat")} />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {formats.map((format) => (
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
        <FieldDescription>{t("export.outputFormatDesc")}</FieldDescription>
      </Field>

      <Field>
        <FieldLabel htmlFor="ocr-language">
          {t("export.ocrLanguage")}
        </FieldLabel>
        <Select
          id="ocr-language"
          items={{ Deutsch: t("export.german"), English: t("export.english") }}
          onValueChange={(value) => {
            if (value) onChange({ target_language: value });
          }}
          value={settings.target_language}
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
  );
}
