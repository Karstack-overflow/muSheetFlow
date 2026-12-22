import ReactCrop, { type Crop } from "react-image-crop";
import "react-image-crop/dist/ReactCrop.css";
import { Maximize } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "../ui/button";
import { Card, CardContent, CardDescription } from "../ui/card";
import ProjectPagePreview from "./ProjectPagePreview";

const FULL_PAGE: Crop = { unit: "%", x: 0, y: 0, width: 100, height: 100 };

export default function CropTool({
  project,
  rotation,
  doSplit,
  cropValue,
  onCropChange,
}: {
  project: string;
  rotation: number;
  doSplit: boolean;
  cropValue: Crop;
  onCropChange: (crop: Crop) => void;
}) {
  const { t } = useTranslation();
  const fullPage = cropValue.width >= 100 && cropValue.height >= 100;

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4">
          <CardDescription className="max-w-3xl">
            <p>{t("crop.instruction")}</p>
            <p>{t("crop.info")}</p>
          </CardDescription>
          <Button variant="outline" disabled={fullPage} onClick={() => onCropChange(FULL_PAGE)}>
            <Maximize />
            {t("crop.fullPage")}
          </Button>
        </CardContent>
      </Card>

      <ProjectPagePreview project={project} rotation={rotation} doSplit={doSplit}>
        {(image, loading) => (
          // Without keepSelection a click beside the frame would leave an empty crop.
          <ReactCrop className="max-h-[75vh]" crop={cropValue} keepSelection minWidth={40} minHeight={40} disabled={loading}
            onChange={(_, percentCrop) => onCropChange(percentCrop)}>
            {image}
          </ReactCrop>
        )}
      </ProjectPagePreview>
    </div>
  );
}
