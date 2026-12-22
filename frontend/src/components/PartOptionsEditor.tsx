import { useState } from "react";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Loader2, Plus, Save, X } from "lucide-react";
import { toast } from "sonner";
import { queryClient } from "@/main";
import { partOptionsQueryOptions, partOptionsSaveMutationOptions } from "@/lib/queries";
import type { PartOptions } from "@/lib/types";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/** The transpositions and clefs both reviews offer for a part. */
export default function PartOptionsEditor() {
  const { t } = useTranslation();
  const { data: saved } = useSuspenseQuery(partOptionsQueryOptions());
  const [edits, setEdits] = useState<PartOptions | null>(null);
  const [key, setKey] = useState("");
  const [clef, setClef] = useState({ Deutsch: "", English: "" });
  const { keys, clefs } = edits ?? saved;
  const change = (changes: Partial<PartOptions>) => setEdits({ keys, clefs, ...changes });

  const save = useMutation({
    ...partOptionsSaveMutationOptions(),
    onSuccess: (options) => {
      queryClient.setQueryData(partOptionsQueryOptions().queryKey, options);
      setEdits(null);
      toast.success(t("partOptions.saved"));
    },
  });

  const keyReady = !!key.trim() && !keys.some((entry) => same(entry, key));
  const clefReady = !!clef.Deutsch.trim() && !!clef.English.trim()
    && !clefs.some((entry) => same(entry.Deutsch, clef.Deutsch) || same(entry.English, clef.English));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">{t("partOptions.description")}</p>
        <Button size="lg" className="ml-auto" disabled={!edits || save.isPending} onClick={() => save.mutate({ keys, clefs })}>
          {save.isPending ? <Loader2 className="animate-spin" /> : <Save />}
          {t("mapping.save")}
        </Button>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("partOptions.keys")}</CardTitle>
            <CardDescription>{t("partOptions.keysHint")}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <ul className="flex flex-wrap gap-2">
              {keys.map((entry) => (
                <li key={entry} className="flex items-center gap-1 rounded-lg border py-0.5 pr-0.5 pl-3 text-sm">
                  {entry}
                  <Button variant="ghost" size="icon-xs" aria-label={t("mapping.remove", { name: entry })}
                    title={t("mapping.remove", { name: entry })}
                    onClick={() => change({ keys: keys.filter((other) => other !== entry) })}>
                    <X />
                  </Button>
                </li>
              ))}
            </ul>
            <form className="flex gap-2" onSubmit={(event) => {
              event.preventDefault();
              if (!keyReady) return;
              change({ keys: [...keys, key.trim()] });
              setKey("");
            }}>
              <Input value={key} maxLength={50} onChange={(event) => setKey(event.target.value)}
                aria-label={t("partOptions.newKey")} placeholder={t("partOptions.newKey")} />
              <Button type="submit" variant="outline" disabled={!keyReady}><Plus />{t("partOptions.add")}</Button>
            </form>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("partOptions.clefs")}</CardTitle>
            <CardDescription>{t("partOptions.clefsHint")}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <ul className="divide-y rounded-lg border">
              {clefs.map((entry) => (
                <li key={entry.Deutsch} className="flex items-center gap-2 py-1 pr-1 pl-3 text-sm">
                  <span className="flex-1">{entry.Deutsch}</span>
                  <span className="flex-1 text-muted-foreground">{entry.English}</span>
                  <Button variant="ghost" size="icon-sm" aria-label={t("mapping.remove", { name: entry.Deutsch })}
                    title={t("mapping.remove", { name: entry.Deutsch })}
                    onClick={() => change({ clefs: clefs.filter((other) => other !== entry) })}>
                    <X />
                  </Button>
                </li>
              ))}
            </ul>
            <form className="flex flex-wrap gap-2" onSubmit={(event) => {
              event.preventDefault();
              if (!clefReady) return;
              change({ clefs: [...clefs, { Deutsch: clef.Deutsch.trim(), English: clef.English.trim() }] });
              setClef({ Deutsch: "", English: "" });
            }}>
              <Input className="min-w-32 flex-1" value={clef.Deutsch} maxLength={50}
                onChange={(event) => setClef({ ...clef, Deutsch: event.target.value })}
                aria-label={t("partOptions.clefGerman")} placeholder={t("partOptions.clefGerman")} />
              <Input className="min-w-32 flex-1" value={clef.English} maxLength={50}
                onChange={(event) => setClef({ ...clef, English: event.target.value })}
                aria-label={t("partOptions.clefEnglish")} placeholder={t("partOptions.clefEnglish")} />
              <Button type="submit" variant="outline" disabled={!clefReady}><Plus />{t("partOptions.add")}</Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
