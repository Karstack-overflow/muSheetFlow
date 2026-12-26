import { useState } from "react";
import { Autocomplete } from "@base-ui/react/autocomplete";
import { ChevronDownIcon, XIcon } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { matchingOptions } from "@/lib/voiceReview";
import SuggestionList from "./SuggestionList";

/** Free text with a list of suggestions, because a print can name parts no list knows. */
export default function PartAssignmentInput({ label, options, value, onChange }: {
  label: string;
  options: string[];
  value: string;
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  // Opening shows every option; only typing narrows the list down.
  const [typed, setTyped] = useState(false);

  return (
    <Autocomplete.Root items={typed ? matchingOptions(options, value) : options} value={value} mode="none" openOnInputClick
      onOpenChange={(open) => { if (!open) setTyped(false); }}
      onValueChange={(next, { reason }) => {
        setTyped(reason === "input-change");
        onChange(next);
      }}>
      <div className="relative">
        <Autocomplete.Input render={<Input className={value ? "pr-14" : "pr-8"} />} aria-label={label} placeholder="–" />
        <Autocomplete.Clear aria-label={t("voiceSplit.clearValue", { field: label })} title={t("voiceSplit.clearValue", { field: label })}
          className="absolute inset-y-0 right-7 flex w-6 items-center justify-center text-muted-foreground outline-none hover:text-foreground focus-visible:text-foreground">
          <XIcon className="size-3.5" />
        </Autocomplete.Clear>
        <Autocomplete.Trigger aria-label={t("voiceSplit.selectValue", { field: label })} tabIndex={-1}
          className="group absolute inset-y-0 right-0 flex w-8 items-center justify-center rounded-r-lg text-muted-foreground outline-none hover:text-foreground">
          <ChevronDownIcon className="size-4 transition-transform group-data-popup-open:rotate-180" />
        </Autocomplete.Trigger>
      </div>
      <SuggestionList value={value} />
    </Autocomplete.Root>
  );
}
