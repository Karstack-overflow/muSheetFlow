import { useEffect, useId, useRef, useState } from "react";
import { Autocomplete } from "@base-ui/react/autocomplete";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { ArrowRight, Check, CheckCheck, Loader2, Pencil, ZoomIn } from "lucide-react";
import { toast } from "sonner";

import { api, API_BASE_URL, serverMessage } from "@/lib/api";
import { EMPTY_ASSIGNMENT } from "@/lib/constants";
import { isOpen, PIECE_FIELDS, pieceRank, sortPieces } from "@/lib/pieces";
import { pieceSaveMutationOptions, piecesQueryOptions, voiceFilePath } from "@/lib/queries";
import type { Piece, PieceDetail, PieceField, ProjectSettings, VoiceAssignment } from "@/lib/types";
import { cn } from "@/lib/utils";
import { assignmentName, matchingOptions } from "@/lib/voiceReview";
import { queryClient } from "@/main";
import PagePreview from "../PagePreview";
import PartAssignmentFields from "../PartAssignmentFields";
import SuggestionList from "../SuggestionList";
import { NeutralBadge, SuccessBadge, WarningBadge } from "../StatusBadges";
import { Button } from "../ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "../ui/dialog";
import { Input } from "../ui/input";
import { Progress, ProgressLabel } from "../ui/progress";
import PieceList from "./PieceList";
import { useAssignmentOptions } from "./useAssignmentOptions";

const NO_NAMES: string[] = [];
/** Same rule as PieceEntry in the backend. */
const NUMBER = /^(\d{1,5}[a-z]?(-\d{1,5}[a-z]?)?)?$/i;

type Options = ReturnType<typeof useAssignmentOptions>;

/** One field: saved when it is left or with Enter. Below it, why it needs a look and what else it could be.
 *  Typing a name offers those already confirmed. */
function DetailInput({ field, detail, names, onSave }: {
  field: PieceField;
  detail: PieceDetail;
  names: string[];
  onSave: (value: string) => void;
}) {
  const { t } = useTranslation();
  const id = useId();
  const [typed, setTyped] = useState<string | null>(null);
  const { value, status, reasons, alternative, suggested } = detail;
  const save = () => {
    if (typed !== null && typed.trim() !== value) onSave(typed.trim());
    setTyped(null);
  };
  const open = status === "unsure" || status === "empty";
  const other = [status === "confirmed" ? suggested : "", alternative].find((text) => text && text !== value);
  return (
    <div className="min-w-0 space-y-1">
      <label htmlFor={id} className="flex items-center gap-1 text-xs text-muted-foreground">
        {t(`scoreExport.${field}`)}
        {status === "confirmed" && <Check className="size-3.5 text-green-700 dark:text-green-400" aria-label={t("pieces.confirmed")} />}
      </label>
      <Autocomplete.Root items={typed?.trim() ? matchingOptions(names, typed) : []} value={typed ?? value} mode="none"
        onValueChange={(next, { reason }) => {
          if (reason === "input-change") setTyped(next);
          if (reason === "item-press") {
            if (next !== value) onSave(next);
            setTyped(null);
          }
        }}>
        <Autocomplete.Input id={id} maxLength={500} aria-describedby={open ? `${id}-hint` : undefined} onBlur={save}
          render={<Input className={cn(status === "unsure" && "border-amber-500", status === "empty" && "border-dashed border-amber-500")} />}
          onKeyDown={(event) => {
            // With a name chosen in the list, Enter takes that name.
            if (event.key === "Enter" && !event.currentTarget.getAttribute("aria-activedescendant")) save();
            if (event.key === "Escape") setTyped(null);
          }} />
        <SuggestionList value={value} />
      </Autocomplete.Root>
      {open && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {reasons.map((reason) => t(`pieces.reasons.${reason}`)).join(" ")}
        </p>
      )}
      {other && (
        <button type="button" onClick={() => onSave(other)}
          className="text-left text-xs text-primary underline-offset-2 outline-none wrap-anywhere hover:underline focus-visible:underline">
          {t("pieces.useOther", { value: other })}
        </button>
      )}
    </div>
  );
}

/** Page or number in the collection. It stands before the title in the file name. */
function NumberInput({ piece, onSave }: { piece: Piece; onSave: (value: string) => void }) {
  const { t } = useTranslation();
  const id = useId();
  const [typed, setTyped] = useState<string | null>(null);
  const invalid = typed !== null && !NUMBER.test(typed.trim());
  const save = () => {
    if (invalid) return;
    if (typed !== null && typed.trim() !== piece.number) onSave(typed.trim());
    setTyped(null);
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="text-xs text-muted-foreground">{t("pieces.number")}</label>
      <Input id={id} className="h-8 w-24" maxLength={20} value={typed ?? piece.number} aria-invalid={invalid}
        placeholder={t("pieces.numberExample")} onChange={(event) => setTyped(event.target.value)} onBlur={save}
        onKeyDown={(event) => {
          if (event.key === "Enter") save();
          if (event.key === "Escape") setTyped(null);
        }} />
      <span className="min-w-0 text-xs text-muted-foreground wrap-anywhere">→ {piece.export_name}</span>
    </div>
  );
}

/** Instrument and part of a single PDF. Without an instrument, the part of all PDFs applies again. */
function PartEditor({ project, piece, common, options, onDone }: {
  project: string; piece: Piece; common: VoiceAssignment; options: Options; onDone: () => void;
}) {
  const { t } = useTranslation();
  const [part, setPart] = useState<VoiceAssignment>({ ...EMPTY_ASSIGNMENT, ...(piece.assignment ?? common) });
  const save = useMutation({
    mutationFn: (value: VoiceAssignment) => api.put(voiceFilePath(project, piece.filename) + "/assignment", value),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["pieces", project] });
      queryClient.invalidateQueries({ queryKey: ["project-files", project] });
      onDone();
    },
    onError: (error) => toast.error(t("parts.saveError"), { description: serverMessage(error) }),
  });
  return (
    <form className="space-y-2 rounded-lg border bg-muted/30 p-3" onSubmit={(event) => { event.preventDefault(); save.mutate(part); }}>
      <PartAssignmentFields value={part} options={options} className="grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1.5fr]"
        onChange={(field, value) => setPart((now) => ({ ...now, [field]: value }))} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={save.isPending}><Check />{t("parts.apply")}</Button>
        {piece.assignment && (
          <Button type="button" size="sm" variant="outline" disabled={save.isPending} onClick={() => save.mutate(EMPTY_ASSIGNMENT)}>
            {t("pieces.likeAll")}
          </Button>
        )}
      </div>
    </form>
  );
}

function PieceStatus({ piece }: { piece: Piece }) {
  const { t } = useTranslation();
  if (!piece.recognized) return <NeutralBadge>{t("pieces.reading")}</NeutralBadge>;
  const rank = pieceRank(piece);
  if (rank < 3) return <WarningBadge>{t("pieces.check")}</WarningBadge>;
  if (rank === 3) return <NeutralBadge>{t("pieces.incomplete")}</NeutralBadge>;
  return <SuccessBadge>{t(rank === 5 ? "pieces.confirmed" : "pieces.recognized")}</SuccessBadge>;
}

function PieceRow({ project, piece, names, common, options }: {
  project: string; piece: Piece; names: string[]; common: VoiceAssignment; options: Options;
}) {
  const { t } = useTranslation();
  const [preview, setPreview] = useState(false);
  const [editingPart, setEditingPart] = useState(false);
  const { mutate: save } = useMutation(pieceSaveMutationOptions(project, piece.filename));
  const path = `${API_BASE_URL}${voiceFilePath(project, piece.filename)}/voice-preview`;
  const part = piece.assignment ?? common;
  return (
    <li className="space-y-3 px-3 py-4 [contain-intrinsic-size:auto_14rem] [content-visibility:auto]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <PieceStatus piece={piece} />
        <span className="min-w-0 text-sm text-muted-foreground wrap-anywhere">{piece.filename}</span>
        <Button type="button" variant="ghost" size="sm" className="ml-auto" aria-expanded={editingPart}
          onClick={() => setEditingPart(!editingPart)}>
          <Pencil />{part.instrument ? assignmentName(part) : t("pieces.setPart")}
        </Button>
      </div>
      {editingPart && <PartEditor project={project} piece={piece} common={common} options={options} onDone={() => setEditingPart(false)} />}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <button type="button" onClick={() => setPreview(true)} aria-label={t("pieces.enlarge", { name: piece.filename })}
          className="relative block w-full self-start overflow-hidden rounded-md border bg-white outline-none hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50">
          <img key={piece.revision} src={`${path}/0?region=header`} alt={t("parts.header")} loading="lazy"
            className="min-h-24 w-full object-contain" />
          <span className="absolute right-2 bottom-2 rounded-md bg-primary p-1 text-primary-foreground" aria-hidden="true">
            <ZoomIn className="size-4" />
          </span>
        </button>
        <div className="space-y-2">
          <NumberInput piece={piece} onSave={(number) => save({ number })} />
          {PIECE_FIELDS.map((field) => (
            <DetailInput key={field} field={field} detail={piece[field]} names={field === "title" ? NO_NAMES : names}
              onSave={(value) => save({ [field]: value })} />
          ))}
          {pieceRank(piece) !== 5 && (
            <Button type="button" variant="outline" size="sm" disabled={!piece.recognized} onClick={() => save("confirm")}>
              <Check />{t("pieces.confirm")}
            </Button>
          )}
        </div>
      </div>
      {preview && (
        <PagePreview title={piece.title.value || piece.filename} description={piece.title.value ? piece.filename : undefined}
          urls={Array.from({ length: piece.page_count ?? 1 }, (_, page) => `${path}/${page}?region=page`)}
          onClose={() => setPreview(false)} />
      )}
    </li>
  );
}

/** Confirm many pieces at once, after a look at what is entered for them. */
function ConfirmAll({ project, pieces }: { project: string; pieces: Piece[] }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const confirm = useMutation({
    mutationFn: () => api.put(`/projects/${encodeURIComponent(project)}/pieces`, Object.fromEntries(pieces.map((piece) =>
      [piece.filename, Object.fromEntries(PIECE_FIELDS.map((field) => [field, piece[field].value]))]))),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["pieces", project] });
      setOpen(false);
    },
    onError: (error) => toast.error(t("pieces.confirmError"), { description: serverMessage(error) }),
  });
  return (
    <>
      <Button size="sm" variant="outline" className="ml-auto" onClick={() => setOpen(true)}>
        <CheckCheck />{t("pieces.confirmAll")}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90vh] grid-rows-[auto_minmax(0,1fr)_auto] sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{t("pieces.confirmAllTitle", { count: pieces.length })}</DialogTitle>
            <DialogDescription>{t("pieces.confirmAllHint")}</DialogDescription>
          </DialogHeader>
          <ul className="divide-y overflow-y-auto text-sm">
            {pieces.map((piece) => (
              <li key={piece.filename} className="py-1.5 wrap-anywhere">
                <span className="font-medium">{piece.title.value}</span>
                {(["composer", "arranger"] as const).filter((field) => piece[field].value).map((field) => (
                  <span key={field} className={piece[field].status === "unsure" ? "text-amber-700 dark:text-amber-400" : "text-muted-foreground"}>
                    {" · "}{field === "arranger" && "Arr. "}{piece[field].value}{piece[field].status === "unsure" && " (?)"}
                  </span>
                ))}
              </li>
            ))}
          </ul>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>{t("pieces.confirmAllBack")}</Button>
            <Button disabled={confirm.isPending} onClick={() => confirm.mutate()}>
              {confirm.isPending ? <Loader2 className="animate-spin" /> : <Check />}{t("pieces.confirmAllApply", { count: pieces.length })}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

/** Title, composer and arranger of every PDF beside the heading they were read from. */
export default function PieceReview({ project, settings, onSettingsChange, onSplit, onContinue }: {
  project: string;
  settings: ProjectSettings;
  onSettingsChange: (updates: Partial<ProjectSettings>) => void;
  onSplit: (filename: string) => void;
  onContinue: () => void;
}) {
  const { t } = useTranslation();
  const options = useAssignmentOptions(settings.target_language);
  const { data, error } = useQuery({
    ...piecesQueryOptions(project),
    refetchInterval: ({ state }) => (state.data?.running || state.data?.pieces.some((piece) => !piece.recognized) ? 1500 : false),
  });
  const { mutate: recognize, error: failed } = useMutation({
    mutationFn: () => api.post(`/projects/${encodeURIComponent(project)}/pieces/recognition`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pieces", project] }),
  });
  // Once per state of the project: a run that cannot start must not be repeated endlessly.
  const started = useRef<string>(undefined);
  const waiting = data?.pieces.filter((piece) => !piece.recognized) ?? [];
  const state = data && !data.running && waiting.length ? waiting.map(({ revision }) => revision).join() : undefined;
  useEffect(() => {
    if (state === undefined || started.current === state) return;
    started.current = state;
    recognize();
  }, [state, recognize]);

  // A row keeps its place while its fields are edited. Choosing a filter sorts again.
  const [ranks, setRanks] = useState<Record<string, number>>({});
  const [onlyOpen, setOnlyOpen] = useState(false);
  const pieces = data?.pieces ?? [];
  const unranked = pieces.filter((piece) => piece.recognized && !(piece.filename in ranks));
  if (unranked.length) setRanks({ ...ranks, ...Object.fromEntries(unranked.map((piece) => [piece.filename, pieceRank(piece)])) });

  if (error) return <p role="alert">{serverMessage(error)}</p>;
  if (!data) return <Loader2 className="mx-auto my-10 animate-spin" />;

  const openCount = pieces.filter((piece) => piece.recognized && isOpen(pieceRank(piece))).length;
  const shown = sortPieces(pieces, ranks).filter(({ filename }) => !onlyOpen || isOpen(ranks[filename] ?? 0));
  const filter = (open: boolean) => {
    setOnlyOpen(open);
    setRanks(Object.fromEntries(pieces.filter((piece) => piece.recognized).map((piece) => [piece.filename, pieceRank(piece)])));
  };
  // Confirmed exactly as listed in the dialog. A title that is missing or uncertain needs a look of its own.
  const ready = shown.filter((piece) => piece.recognized && pieceRank(piece) >= 2 && pieceRank(piece) !== 5);
  const common = { ...EMPTY_ASSIGNMENT, ...settings.part };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="max-w-2xl text-sm text-muted-foreground">{t("pieces.description")}</p>
        <Button onClick={onContinue}>{t("files.continue")}<ArrowRight /></Button>
      </div>
      {failed && <p role="alert" className="text-sm text-destructive">{serverMessage(failed)}</p>}
      {waiting.length > 0 && !failed && (
        <Progress value={(pieces.length - waiting.length) * 100 / pieces.length}>
          <ProgressLabel className="flex items-center gap-2">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />{t("pieces.readingAll")}
          </ProgressLabel>
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {t("voiceSplit.progress.count", { done: pieces.length - waiting.length, total: pieces.length })}
          </span>
        </Progress>
      )}
      <div className="flex flex-wrap gap-1" role="group" aria-label={t("pieces.filter")}>
        <Button size="sm" variant={onlyOpen ? "outline" : "default"} aria-pressed={!onlyOpen} onClick={() => filter(false)}>
          {t("pieces.all", { count: pieces.length })}
        </Button>
        <Button size="sm" variant={onlyOpen ? "default" : "outline"} aria-pressed={onlyOpen} onClick={() => filter(true)}>
          {t("pieces.open", { count: openCount })}
        </Button>
        {ready.length > 1 && <ConfirmAll project={project} pieces={ready} />}
        <PieceList project={project} pieces={pieces} disabled={waiting.length > 0} list={settings.piece_list ?? ""}
          onListChange={(piece_list) => onSettingsChange({ piece_list })} onSplit={onSplit} />
      </div>
      {shown.length === 0 ? <p className="text-muted-foreground">{t("pieces.nothingOpen")}</p> : (
        <ul className="divide-y rounded-xl border bg-card">
          {shown.map((piece) => <PieceRow key={piece.filename} project={project} piece={piece} names={data.names} common={common} options={options} />)}
        </ul>
      )}
    </div>
  );
}
