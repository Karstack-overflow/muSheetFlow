import { ChevronDown } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";

export default function PartAssignmentInput({ label, options, value, onChange }: {
  label: string;
  options: string[];
  value: string;
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  const selectLabel = t("voiceSplit.selectValue", { field: label });
  return (
    <div className="relative">
      <Input aria-label={label} placeholder={label} className="pr-9" value={value}
        onChange={(event) => onChange(event.target.value)} />
      <div className="absolute inset-y-0 right-0 flex w-8 items-center justify-center rounded-r-md border-l focus-within:ring-2 focus-within:ring-ring">
        <ChevronDown className="size-4" aria-hidden="true" />
        <select aria-label={selectLabel} title={selectLabel} value=""
          className="absolute inset-0 w-full cursor-pointer opacity-0"
          onChange={(event) => onChange(event.target.value)}>
          <option value="" disabled>{selectLabel}</option>
          {options.map((option) => <option key={option}>{option}</option>)}
        </select>
      </div>
    </div>
  );
}
