import { createFileRoute } from "@tanstack/react-router";
import { Plus, Save, Trash2, Table as TableIcon, Loader2 } from "lucide-react";
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { useMutation, useSuspenseQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import {
  mappingsQueryOptions,
  mappingSaveMutationOptions,
  partOptionsQueryOptions,
} from "../lib/queries";
import ExportFoldersEditor from "@/components/ExportFoldersEditor";
import PartOptionsEditor from "@/components/PartOptionsEditor";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Mapping } from "@/lib/types";
import { ScrollArea } from "@/components/ui/scroll-area";
import { queryClient } from "@/main";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";

const tabs = ["instruments", "options", "folders"] as const;

export const Route = createFileRoute("/mapping")({
  validateSearch: (search: Record<string, unknown>): { tab?: (typeof tabs)[number] } => {
    const tab = tabs.find((name) => name === search.tab);
    return tab ? { tab } : {};
  },
  component: InstrumentsPage,
  loader: async ({ context: { queryClient } }) => {
    await Promise.all([
      queryClient.ensureQueryData(mappingsQueryOptions()),
      queryClient.ensureQueryData(partOptionsQueryOptions()),
    ]);
  },
  staticData: { title: "nav.mapping", icon: TableIcon, sortIndex: 30 },
});

function InstrumentsPage() {
  const { t } = useTranslation();
  const { tab = "instruments" } = Route.useSearch();
  const navigate = Route.useNavigate();
  // All panels stay mounted, so switching between them keeps unsaved edits.
  return (
    <Tabs value={tab} onValueChange={(next) => navigate({ search: { tab: next }, replace: true })} className="gap-4">
      <h1 className="text-2xl font-semibold">{t("mapping.title")}</h1>
      <TabsList>
        <TabsTrigger value="instruments" className="px-3">{t("mapping.title")}</TabsTrigger>
        <TabsTrigger value="options" className="px-3">{t("partOptions.title")}</TabsTrigger>
        <TabsTrigger value="folders" className="px-3">{t("folders.title")}</TabsTrigger>
      </TabsList>
      <TabsContent value="instruments" keepMounted><MappingEditor /></TabsContent>
      <TabsContent value="options" keepMounted><PartOptionsEditor /></TabsContent>
      <TabsContent value="folders" keepMounted><ExportFoldersEditor /></TabsContent>
    </Tabs>
  );
}

function MappingEditor() {
  const { data: mappings } = useSuspenseQuery(mappingsQueryOptions());
  const [mappingCopy, setMappingCopy] = useState(JSON.stringify(mappings));
  const [mapping, setMapping] = useState<Mapping[]>(mappings || []);
  const { t } = useTranslation();

  const saveMappingMutation = useMutation({
    ...mappingSaveMutationOptions(),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["mapping"],
        refetchType: "all",
      });
      toast.success(t("mapping.saved"));
      setMappingCopy(JSON.stringify(mapping));
    },
  });

  const addRow = () => {
    setMapping([{ Term: "", English: "", Deutsch: "" }, ...mapping]);
  };

  const updateRow = (
    index: number,
    field: "Term" | "English" | "Deutsch",
    value: string,
  ) => {
    // Copy the row: it also belongs to the query cache behind the instrument dropdowns.
    setMapping(mapping.map((row, i) => (i === index ? { ...row, [field]: value } : row)));
  };

  const removeRow = (index: number) => {
    const next = [...mapping];
    next.splice(index, 1);
    setMapping(next);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-192px)] min-h-80 gap-2">
      <div className="flex flex-col gap-2">
        <p className="text-sm text-muted-foreground">
          {t("mapping.description")}
        </p>
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            size="lg"
            onClick={addRow}
          >
            <Plus /> {t("mapping.newMapping")}
          </Button>
          <Button
            onClick={() => saveMappingMutation.mutate(mapping)}
            size="lg"
            disabled={
              JSON.stringify(mapping) === mappingCopy ||
              saveMappingMutation.isPending
            }
          >
            {saveMappingMutation.isPending ? (
              <Loader2 className="animate-spin" />
            ) : (
              <Save />
            )}
            {t("mapping.save")}
          </Button>
        </div>
      </div>
      <ScrollArea className="grow flex-1 min-h-0">
        <Table className="rounded-header-md">
          <TableHeader className="bg-muted">
            <TableRow>
              <TableHead>{t("mapping.term")}</TableHead>
              <TableHead>{t("mapping.german")}</TableHead>
              <TableHead>{t("mapping.english")}</TableHead>
              <TableHead></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {mapping.map((row, idx) => (
              <TableRow key={idx}>
                <TableCell className="w-1/2">
                  <Input
                    className="min-w-32"
                    value={row.Term}
                    onChange={(e) => updateRow(idx, "Term", e.target.value)}
                    placeholder={t("mapping.termPlaceholder")}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    className="min-w-32"
                    value={row.Deutsch}
                    onChange={(e) => updateRow(idx, "Deutsch", e.target.value)}
                    placeholder={t("mapping.germanPlaceholder")}
                  />
                </TableCell>
                <TableCell>
                  <Input
                    className="min-w-32"
                    value={row.English}
                    onChange={(e) => updateRow(idx, "English", e.target.value)}
                    placeholder={t("mapping.englishPlaceholder")}
                  />
                </TableCell>
                <TableCell className="w-16 shrink-0">
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => removeRow(idx)}
                    aria-label={t("mapping.remove", { name: row.Deutsch || row.Term })}
                    title={t("mapping.remove", { name: row.Deutsch || row.Term })}
                  >
                    <Trash2 className="text-destructive" />
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </ScrollArea>
    </div>
  );
}
