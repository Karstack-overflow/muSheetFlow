import { Button } from "@/components/ui/button";
import { RotateCw, RotateCcw } from "lucide-react";
import { Field, FieldGroup } from "../ui/field";
import { Checkbox } from "../ui/checkbox";
import { Label } from "../ui/label";
import { Card, CardContent, CardDescription, CardHeader } from "../ui/card";
import { useTranslation } from "react-i18next";
import ProjectPagePreview from "./ProjectPagePreview";

export default function RotationTool({
  project,
  rotationValue: rotation,
  doSplitValue: doSplit,
  onRotationChange,
  onSplitChange,
}: {
  project: string;
  rotationValue: number;
  doSplitValue: boolean;
  onRotationChange: (rotation: number) => void;
  onSplitChange: (doSplit: boolean) => void;
}) {
  const { t } = useTranslation();

  const rotate = (degrees: number) => {
    onRotationChange((rotation + degrees + 360) % 360);
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardDescription>{t("rotation.description")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <FieldGroup className="max-w-sm">
            <Field orientation="horizontal">
              <Checkbox
                id="split"
                name="split"
                checked={doSplit}
                onCheckedChange={onSplitChange}
              />
              <Label htmlFor="split" className="leading-snug">{t("rotation.splitA3")}</Label>
            </Field>
          </FieldGroup>
          <div className="flex gap-2 justify-end">
            <Button
              variant="outline"
              onClick={() => rotate(90)}
            >
              <RotateCcw /> {t("rotation.left")}
            </Button>
            <Button
              variant="outline"
              onClick={() => rotate(-90)}
            >
              <RotateCw /> {t("rotation.right")}
            </Button>
          </div>
        </CardContent>
      </Card>

      <ProjectPagePreview project={project} rotation={rotation} doSplit={doSplit} />
    </div>
  );
}
