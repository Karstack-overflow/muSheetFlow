import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { partAssignmentOptions } from "@/lib/constants";
import { mappingsQueryOptions, partOptionsQueryOptions } from "@/lib/queries";

/** The instruments, transpositions and clefs offered for a part. */
export function useAssignmentOptions(targetLanguage: string) {
  const mappings = useQuery(mappingsQueryOptions());
  const partOptions = useQuery(partOptionsQueryOptions());
  const instrumentNames = useMemo(
    () => Array.from(new Set((mappings.data ?? []).map((m) => (m as Record<string, string>)[targetLanguage] || m.English).filter(Boolean))).sort(),
    [mappings.data, targetLanguage],
  );
  return partAssignmentOptions(instrumentNames, partOptions.data ?? { keys: [], clefs: [] }, targetLanguage);
}
