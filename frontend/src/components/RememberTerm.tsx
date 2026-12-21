import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";

import { api } from "@/lib/api";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

export default function RememberTerm({ instrument, language, hint }: {
  instrument: string;
  language: string;
  hint: string;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [term, setTerm] = useState(() => hint
    .replace(/\b(?:in |en )?(?:Bb|Eb|Sib|Mib|Fa|[BCF]|I{1,3}|IV|V|\d+)\b/gi, " ")
    .replace(/\s+/g, " ").trim().slice(0, 60));
  const save = useMutation({
    mutationFn: () => api.post("/mapping/terms", { term, instrument, language }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["mapping"] });
      toast.success(t("review.termSaved"));
    },
    onError: () => toast.error(t("review.termError")),
  });

  return (
    <details className="text-sm">
      <summary className="cursor-pointer">{t("review.remember")}</summary>
      <p className="my-2 text-xs text-muted-foreground">{t("review.termHelp")}</p>
      <div className="flex flex-wrap gap-2">
        <Input aria-label={t("review.term")} value={term} maxLength={60}
          onChange={(event) => setTerm(event.target.value)} />
        <Button size="sm" variant="outline" disabled={!term.trim() || save.isPending}
          onClick={() => save.mutate()}>
          {t("review.addTerm", { instrument })}
        </Button>
      </div>
    </details>
  );
}
