import { useId, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowLeft, Check, FileUp, ListChecks, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { api, serverMessage } from "@/lib/api";
import type { Piece, PieceListMatch } from "@/lib/types";
import { queryClient } from "@/main";
import { Button } from "../ui/button";
import { Checkbox } from "../ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "../ui/dialog";

/** What the list says about one PDF. A title is only replaced where the page gave no reliable one. */
type Proposal = { filename: string; number: string; title?: string; shown: string };

function proposalFor(piece: Piece, number: string, listed: string): Proposal {
  const open = piece.title.status === "unsure" || piece.title.status === "empty";
  return { filename: piece.filename, number, title: open ? listed : undefined, shown: open ? listed : piece.title.value || piece.filename };
}

function Comparison({ match, pieces, onBack, onApply, pending }: {
  match: PieceListMatch;
  pieces: Piece[];
  onBack: () => void;
  onApply: (proposals: Proposal[]) => void;
  pending: boolean;
}) {
  const { t } = useTranslation();
  const [left, setLeft] = useState<string[]>([]);
  const byName = new Map(pieces.map((piece) => [piece.filename, piece]));
  const rows = match.entries.map((entry) => ({
    ...entry,
    proposals: entry.pieces.flatMap(({ filename, title }) => {
      const piece = byName.get(filename);
      return piece ? [proposalFor(piece, entry.number, title)] : [];
    }),
  }));
  const missing = rows.filter(({ proposals }) => !proposals.length);
  const chosen = rows.flatMap(({ proposals }) => proposals).filter(({ filename }) => !left.includes(filename));
  if (!rows.length) return (
    <>
      <p role="alert">{t("pieces.list.nothing")}</p>
      <Button variant="outline" className="self-start" onClick={onBack}><ArrowLeft />{t("pieces.list.back")}</Button>
    </>
  );
  return (
    <>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto text-sm" tabIndex={0}>
        <p>{t("pieces.list.found", { found: rows.length - missing.length, total: rows.length })}</p>
        {missing.length > 0 && (
          <section className="rounded-lg border border-amber-500 p-3">
            <h3 className="font-medium">{t("pieces.list.missing")}</h3>
            <ul>{missing.map(({ number, title }) => <li key={number + title}>{number} {title}</li>)}</ul>
          </section>
        )}
        {match.unlisted.length > 0 && (
          <section className="rounded-lg border border-amber-500 p-3">
            <h3 className="font-medium">{t("pieces.list.unlisted")}</h3>
            <ul>{match.unlisted.map((filename) => <li key={filename} className="wrap-anywhere">{filename}</li>)}</ul>
          </section>
        )}
        <p className="text-muted-foreground">{t("pieces.list.hint")}</p>
        <ul className="divide-y rounded-lg border" aria-label={t("pieces.list.newName")}>
          {rows.filter(({ proposals }) => proposals.length).map(({ number, title, proposals }) => (
            <li key={number + title} className="space-y-1 px-3 py-2">
              {proposals.map(({ filename, shown }) => (
                <label key={filename} className="flex items-start gap-2">
                  <Checkbox className="mt-0.5" checked={!left.includes(filename)}
                    onCheckedChange={(checked) => setLeft(checked ? left.filter((name) => name !== filename) : [...left, filename])} />
                  <span className="min-w-0 wrap-anywhere">
                    <span className="font-medium">{number} - {shown}</span>
                    <span className="block text-xs text-muted-foreground">{filename}</span>
                  </span>
                </label>
              ))}
              {proposals.length > 1 && <p className="text-xs text-muted-foreground">{t("pieces.list.several")}</p>}
            </li>
          ))}
        </ul>
      </div>
      <div className="flex flex-wrap justify-between gap-2">
        <Button variant="outline" onClick={onBack}><ArrowLeft />{t("pieces.list.back")}</Button>
        <Button disabled={!chosen.length || pending} onClick={() => onApply(chosen)}>
          {pending ? <Loader2 className="animate-spin" /> : <Check />}{t("pieces.list.apply", { count: chosen.length })}
        </Button>
      </div>
    </>
  );
}

/** Number the pieces after a table of contents and show what is missing or not listed. */
export default function PieceList({ project, pieces, disabled }: { project: string; pieces: Piece[]; disabled: boolean }) {
  const { t } = useTranslation();
  const id = useId();
  const file = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const path = `/projects/${encodeURIComponent(project)}/pieces`;
  const load = useMutation({
    mutationFn: async (list: File) => {
      const form = new FormData();
      form.append("file", list);
      return (await api.post<{ text: string }>(`${path}/list-text`, form)).data.text;
    },
    onSuccess: setText,
    onError: (error) => toast.error(t("pieces.list.loadError"), { description: serverMessage(error) }),
  });
  const compare = useMutation({
    mutationFn: async () => (await api.post<PieceListMatch>(`${path}/list`, { text })).data,
    onError: (error) => toast.error(t("pieces.list.loadError"), { description: serverMessage(error) }),
  });
  const apply = useMutation({
    mutationFn: (proposals: Proposal[]) => api.put(path, Object.fromEntries(
      proposals.map(({ filename, number, title }) => [filename, title === undefined ? { number } : { number, title }]))),
    onSuccess: async (_, proposals) => {
      await queryClient.invalidateQueries({ queryKey: ["pieces", project] });
      toast.success(t("pieces.list.applied", { count: proposals.length }));
      setOpen(false);
      compare.reset();
    },
    onError: (error) => toast.error(t("parts.saveError"), { description: serverMessage(error) }),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" variant="outline" className="ml-auto" disabled={disabled} />}>
        <ListChecks />{t("pieces.list.open")}
      </DialogTrigger>
      <DialogContent className="flex max-h-[90vh] flex-col sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("pieces.list.title")}</DialogTitle>
          <DialogDescription>{t("pieces.list.description")}</DialogDescription>
        </DialogHeader>
        {compare.data ? (
          <Comparison match={compare.data} pieces={pieces} pending={apply.isPending}
            onBack={() => compare.reset()} onApply={(proposals) => apply.mutate(proposals)} />
        ) : (
          <>
            <label htmlFor={id} className="sr-only">{t("pieces.list.text")}</label>
            <textarea id={id} value={text} maxLength={100000} onChange={(event) => setText(event.target.value)}
              className="min-h-64 w-full flex-1 rounded-lg border bg-transparent p-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50" />
            <input ref={file} type="file" accept=".pdf,.txt,.csv" className="hidden" aria-label={t("pieces.list.load")}
              onChange={(event) => {
                const list = event.target.files?.[0];
                if (list) load.mutate(list);
                event.target.value = "";
              }} />
            <div className="flex flex-wrap justify-between gap-2">
              <Button variant="outline" disabled={load.isPending} onClick={() => file.current?.click()}>
                {load.isPending ? <Loader2 className="animate-spin" /> : <FileUp />}{t("pieces.list.load")}
              </Button>
              <Button disabled={!text.trim() || compare.isPending} onClick={() => compare.mutate()}>
                {compare.isPending && <Loader2 className="animate-spin" />}{t("pieces.list.compare")}
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
