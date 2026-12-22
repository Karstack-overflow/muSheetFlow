import { useState } from "react";
import { Autocomplete } from "@base-ui/react/autocomplete";
import { CheckIcon, ChevronDownIcon, XIcon } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { matchingOptions } from "@/lib/voiceReview";

// The list opens at the current value, once the popup has its size. Setting scrollTop
// leaves the page behind it in place.
function scrollToCurrent(item: HTMLElement | null) {
  requestAnimationFrame(() => {
    const list = item?.parentElement;
    if (list) list.scrollTop = item.offsetTop - (list.clientHeight - item.offsetHeight) / 2;
  });
}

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
      <Autocomplete.Portal>
        <Autocomplete.Positioner sideOffset={4} align="start" className="isolate z-50 outline-none">
          <Autocomplete.Popup className="w-(--anchor-width) min-w-40 origin-(--transform-origin) overflow-hidden rounded-lg bg-popover text-popover-foreground shadow-md ring-1 ring-foreground/10 duration-100 data-empty:hidden data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95">
            <Autocomplete.List className="relative max-h-[min(18rem,var(--available-height))] scroll-py-1 overflow-y-auto overscroll-contain p-1">
              {(option: string) => (
                <Autocomplete.Item key={option} value={option} ref={option === value ? scrollToCurrent : undefined}
                  className="flex cursor-default items-center justify-between gap-2 rounded-md px-2 py-1.5 text-sm outline-none select-none data-highlighted:bg-accent data-highlighted:text-accent-foreground">
                  {option}
                  {option === value && <CheckIcon className="size-4 shrink-0 text-primary" />}
                </Autocomplete.Item>
              )}
            </Autocomplete.List>
          </Autocomplete.Popup>
        </Autocomplete.Positioner>
      </Autocomplete.Portal>
    </Autocomplete.Root>
  );
}
