import { Autocomplete } from "@base-ui/react/autocomplete";
import { CheckIcon } from "lucide-react";

// The list opens at the current value, once the popup has its size. Setting scrollTop
// leaves the page behind it in place.
function scrollToCurrent(item: HTMLElement | null) {
  requestAnimationFrame(() => {
    const list = item?.parentElement;
    if (list) list.scrollTop = item.offsetTop - (list.clientHeight - item.offsetHeight) / 2;
  });
}

/** The list under a text field, for use inside Autocomplete.Root. */
export default function SuggestionList({ value }: { value: string }) {
  return (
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
  );
}
