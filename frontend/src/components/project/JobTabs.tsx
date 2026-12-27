import { useTranslation } from "react-i18next";
import { TabsList, TabsTrigger } from "../ui/tabs";

const STEPS = [
  { value: "upload", label: "project.managePdfs" },
  { value: "prepare", label: "project.prepare" },
  { value: "parts", label: "project.parts" },
  { value: "settings", label: "project.exportSettings" },
] as const;

/** The way through a project from the first PDF to the export job. */
export const JobTabs = ({ hasFiles, pieces = false }: { hasFiles: boolean; pieces?: boolean }) => {
  const { t } = useTranslation();
  return (
    <div className="overflow-x-auto border-b">
      <TabsList variant="line" className="h-10! w-full justify-start gap-0 sm:w-fit sm:gap-4">
        {STEPS.map(({ value, label }, index) => (
          <TabsTrigger key={value} value={value} disabled={index > 0 && !hasFiles} className="group/step after:bg-primary">
            <span className="hidden size-5 sm:flex items-center justify-center rounded-full bg-muted text-xs tabular-nums group-data-active/step:bg-primary group-data-active/step:text-primary-foreground"
              aria-hidden="true">
              {index + 1}
            </span>
            {t(pieces && value === "parts" ? "pieces.step" : label)}
          </TabsTrigger>
        ))}
      </TabsList>
    </div>
  );
};
