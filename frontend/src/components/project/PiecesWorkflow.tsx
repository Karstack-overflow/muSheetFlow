import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { FileInfo, ProjectSettings } from "@/lib/types";
import { Tabs, TabsContent } from "../ui/tabs";
import FileList from "./FileList";
import { JobTabs } from "./JobTabs";
import CommonPartCard from "./CommonPartCard";
import PieceReview from "./PieceReview";
import PieceZipStep from "./PieceZipStep";
import PrepareStep from "./PrepareStep";

/** One part, many pieces: split books before reading the titles. */
export default function PiecesWorkflow({ project, files, settings, onSettingsChange }: {
  project: string;
  files: FileInfo[];
  settings: ProjectSettings;
  onSettingsChange: (updates: Partial<ProjectSettings>) => void;
}) {
  const { t } = useTranslation();
  const [prepareFile, setPrepareFile] = useState<string | null>(null);
  const open = (tab: string) => onSettingsChange({ tab });
  return (
    <Tabs value={files.length > 0 ? settings.tab : "upload"} className="gap-4" onValueChange={open}>
      <JobTabs hasFiles={files.length > 0} pieces />
      <TabsContent value="upload" className="space-y-4">
        <CommonPartCard settings={settings} onChange={(part) => onSettingsChange({ part })} />
        <FileList project={project} files={files} pieces onContinue={() => open("prepare")} />
      </TabsContent>
      <TabsContent value="prepare">
        <PrepareStep project={project} files={files} selected={prepareFile} onSelect={setPrepareFile}
          // Pages that are not drawn again keep the size they were cut to.
          settings={settings.process_pages ? settings : { ...settings, output_format: "As cropped" }}
          onSettingsChange={onSettingsChange}
          continueLabel={t("pieces.toReview")} onContinue={() => open("parts")} />
      </TabsContent>
      <TabsContent value="parts">
        <PieceReview project={project} settings={settings} onSettingsChange={onSettingsChange}
          onSplit={(filename) => { setPrepareFile(filename); open("prepare"); }} onContinue={() => open("settings")} />
      </TabsContent>
      <TabsContent value="settings">
        <PieceZipStep project={project} settings={settings} onSettingsChange={onSettingsChange} onReview={() => open("parts")} />
      </TabsContent>
    </Tabs>
  );
}
