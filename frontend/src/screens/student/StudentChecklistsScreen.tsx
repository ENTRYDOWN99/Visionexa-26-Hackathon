import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CheckSquare, Plus, Sparkles } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { ChecklistView, StudentChecklistTemplate } from "../../lib/api";
import { LANGUAGES } from "../../lib/format";
import { ChecklistCard } from "../../components/domain/ChecklistCard";
import { PageHeader } from "../../components/layout/PageHeader";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { Input, Select } from "../../components/ui/Input";

export function StudentChecklistsScreen() {
  const { studentRequest } = useAuth();
  const toast = useToast();
  const [checklists, setChecklists] = useState<ChecklistView[]>([]);
  const [templates, setTemplates] = useState<StudentChecklistTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [togglingItemId, setTogglingItemId] = useState<string | null>(null);

  const [selectedTplId, setSelectedTplId] = useState("");
  const [starting, setStarting] = useState(false);

  // AI-generated personalized checklist
  const [topic, setTopic] = useState("");
  const [genLang, setGenLang] = useState("en");
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cls, tpls] = await Promise.all([
        studentRequest<ChecklistView[]>("/api/student/checklists"),
        studentRequest<StudentChecklistTemplate[]>("/api/student/checklist-templates"),
      ]);
      setChecklists(cls);
      setTemplates(tpls);
      setSelectedTplId((prev) => prev || tpls[0]?.template_id || "");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [studentRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleToggle = async (checklistId: string, itemId: string, done: boolean) => {
    setTogglingItemId(itemId);
    try {
      const updated = await studentRequest<ChecklistView>(
        `/api/student/checklists/${encodeURIComponent(checklistId)}/items/${encodeURIComponent(itemId)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ done }),
        },
      );
      setChecklists((prev) =>
        prev.map((cl) => (cl.checklist_id === checklistId ? updated : cl)),
      );
    } catch (err) {
      toast.error("Could not update checklist item", (err as Error).message);
    } finally {
      setTogglingItemId(null);
    }
  };

  const handleStartFromTemplate = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedTplId) return;
    setStarting(true);
    try {
      const created = await studentRequest<ChecklistView>(
        `/api/student/checklists/from-template/${encodeURIComponent(selectedTplId)}`,
        { method: "POST" },
      );
      setChecklists((prev) => [created, ...prev]);
      toast.success("Checklist started", created.title);
    } catch (err) {
      toast.error("Could not start checklist", (err as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = topic.trim();
    if (cleaned.length < 3) return;
    setGenerating(true);
    try {
      const created = await studentRequest<ChecklistView>("/api/student/checklists/generate", {
        method: "POST",
        body: JSON.stringify({ topic: cleaned, language: genLang }),
      });
      setChecklists((prev) => [created, ...prev]);
      setTopic("");
      toast.success(
        "Personalized checklist generated",
        `${created.total} source-grounded step(s) saved.`,
      );
    } catch (err) {
      toast.error("Could not generate checklist", (err as Error).message);
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="My Checklists"
        subtitle="Start from a staff-authored template or generate a personalized, source-grounded checklist from published college documents."
      />

      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        {/* AI Personalized Checklist Generator */}
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
            <h2 className="text-base font-semibold text-[#0F172A]">Generate personalized checklist</h2>
          </div>
          <p className="text-xs text-[#64748B]">
            Every generated step is verified against active institutional documents — ungrounded steps are automatically dropped.
          </p>
          <form onSubmit={handleGenerate} className="space-y-3">
            <Input
              label="Procedure or application topic"
              placeholder="e.g. Internal assessment & practical exam rules"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Select label="Language" value={genLang} onChange={(e) => setGenLang(e.target.value)}>
                  {LANGUAGES.map((l) => (
                    <option key={l.value} value={l.value}>
                      {l.label}
                    </option>
                  ))}
                </Select>
              </div>
              <Button
                type="submit"
                variant="primary"
                loading={generating}
                disabled={topic.trim().length < 3}
                iconLeft={<Sparkles className="h-4 w-4" aria-hidden="true" />}
              >
                Generate
              </Button>
            </div>
          </form>
        </Card>

        {/* Staff Template Picker */}
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            <CheckSquare className="h-4 w-4 text-[#0F2A33]" aria-hidden="true" />
            <h2 className="text-base font-semibold text-[#0F172A]">Start from a staff template</h2>
          </div>
          <p className="text-xs text-[#64748B]">
            Pre-verified process checklists created by college administrators.
          </p>
          {templates.length === 0 ? (
            <p className="rounded-lg bg-[#F8FAFC] p-3 text-xs text-[#64748B]">
              No staff checklist templates have been published yet. Try generating a personalized checklist on the left.
            </p>
          ) : (
            <form onSubmit={handleStartFromTemplate} className="space-y-3">
              <Select
                label="Choose template"
                value={selectedTplId}
                onChange={(e) => setSelectedTplId(e.target.value)}
              >
                {templates.map((t) => (
                  <option key={t.template_id} value={t.template_id}>
                    {t.title} ({t.topic} · {t.item_count} steps)
                  </option>
                ))}
              </Select>
              <Button
                type="submit"
                variant="navy"
                loading={starting}
                disabled={!selectedTplId}
                iconLeft={<Plus className="h-4 w-4" aria-hidden="true" />}
              >
                Start template checklist
              </Button>
            </form>
          )}
        </Card>
      </div>

      {loading && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && checklists.length === 0 && (
        <EmptyState
          icon={<CheckSquare className="h-5 w-5" aria-hidden="true" />}
          title="No active checklists yet"
          description="Generate a personalized checklist above or start from a staff-authored template."
        />
      )}

      {!loading && !error && checklists.length > 0 && (
        <div className="grid gap-4 lg:grid-cols-2">
          {checklists.map((cl) => (
            <ChecklistCard
              key={cl.checklist_id}
              checklist={cl}
              togglingItemId={togglingItemId}
              onToggle={(cid, iid, done) => void handleToggle(cid, iid, done)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
