import { useState } from "react";
import { useTranslation } from "react-i18next";
import { API_BASE_URL } from "@/lib/api";
import { Button } from "../ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../ui/dialog";

function PreviewImage({ url, label }: { url: string; label: string }) {
  const { t } = useTranslation();
  const [failed, setFailed] = useState(false);
  if (failed) return <p role="alert">{t("voiceSplit.previewError")}</p>;
  return <img src={url} alt={label} className="w-full rounded bg-white" onError={() => setFailed(true)} />;
}

export default function VoicePagePreview({ project, filename, page, turn, revision, onClose }: {
  project: string;
  filename: string;
  page: number;
  turn: number;
  revision: string;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [region, setRegion] = useState<"header" | "page">("header");
  const label = t("voiceSplit.page", { n: page + 1 });
  const url = `${API_BASE_URL}/projects/${encodeURIComponent(project)}/files/${encodeURIComponent(filename)}/voice-preview/${page}?region=${region}&revision=${revision}&turn=${turn}`;

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent className="flex max-h-[90vh] flex-col sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>{label}</DialogTitle>
          <DialogDescription>{filename}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant={region === "header" ? "default" : "outline"} aria-pressed={region === "header"}
            onClick={() => setRegion("header")}>{t("voiceSplit.previewHeader")}</Button>
          <Button size="sm" variant={region === "page" ? "default" : "outline"} aria-pressed={region === "page"}
            onClick={() => setRegion("page")}>{t("voiceSplit.previewFullPage")}</Button>
        </div>
        <div className="min-h-0 overflow-y-auto" tabIndex={0} aria-label={label}>
          <PreviewImage key={url} url={url} label={label} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
