import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, ClipboardList, Copy, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { AdminChecklistTemplate } from "../../lib/api";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { Dialog } from "../../components/ui/Dialog";
import { Input } from "../../components/ui/Input";

interface DraftTask {
  key: string;
  task: string;
  required_doc: string;
}

export function ChecklistTemplatesScreen({ isAdmin }: { isAdmin: boolean }) {
  const { staffRequest } = useAuth();
  const toast = useToast();
  const [rows, setRows] = useState<AdminChecklistTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Create dialog
  const [showCreate, setShowCreate] = useState(false);
  const [topic, setTopic] = useState("");
  const [title, setTitle] = useState("");
  const [deadlineNote, setDeadlineNote] = useState("");
  const [tasks, setTasks] = useState<DraftTask[]>([
    { key: "t1", task: "", required_doc: "" },
  ]);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setRows(await staffRequest<AdminChecklistTemplate[]>("/api/admin/checklist-templates"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  const copyTemplateId = async (id: string) => {
    try {
      await navigator.clipboard.writeText(id);
      setCopiedId(id);
      toast.success("Template ID copied", "Share it with students to start this checklist in My Space.");
      window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 2500);
    } catch {
      toast.warning("Copy manually", id);
    }
  };

  const addTask = () => {
    setTasks((prev) => [...prev, { key: `${Date.now()}`, task: "", required_doc: "" }]);
  };

  const removeTask = (key: string) => {
    setTasks((prev) => (prev.length > 1 ? prev.filter((t) => t.key !== key) : prev));
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = tasks
      .map((t) => ({ task: t.task.trim(), required_doc: t.required_doc.trim() }))
      .filter((t) => t.task.length > 0);
    if (!topic.trim() || !title.trim() || cleaned.length === 0) {
      toast.warning("Missing fields", "Provide topic, title, and at least one task.");
      return;
    }
    setCreating(true);
    try {
      await staffRequest("/api/admin/checklist-templates", {
        method: "POST",
        body: JSON.stringify({
          topic: topic.trim(),
          title: title.trim(),
          deadline_note: deadlineNote.trim(),
          items: cleaned,
        }),
      });
      toast.success("Checklist template created");
      setShowCreate(false);
      setTopic("");
      setTitle("");
      setDeadlineNote("");
      setTasks([{ key: "t1", task: "", required_doc: "" }]);
      await load();
    } catch (err) {
      toast.error("Could not create template", (err as Error).message);
    } finally {
      setCreating(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Checklist Templates"
        subtitle="Create reusable step-by-step checklists that students can instantiate in My Space using the template ID."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              loading={loading}
              iconLeft={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Refresh
            </Button>
            {isAdmin && (
              <Button
                variant="primary"
                size="sm"
                onClick={() => setShowCreate(true)}
                iconLeft={<Plus className="h-4 w-4" aria-hidden="true" />}
              >
                Create template
              </Button>
            )}
          </>
        }
      />

      {loading && rows.length === 0 && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && rows.length === 0 && (
        <EmptyState
          icon={<ClipboardList className="h-5 w-5" aria-hidden="true" />}
          title="No checklist templates yet"
          description={isAdmin ? "Create your first template to guide students through admissions, exams, or scholarships." : "No checklist templates have been created by administrators yet."}
        />
      )}

      {!loading && !error && rows.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {rows.map((tpl) => (
            <Card key={tpl.template_id} className="flex flex-col justify-between gap-3">
              <div>
                <Badge tone="info" className="capitalize mb-2">{tpl.topic}</Badge>
                <h3 className="text-base font-semibold text-[#0F172A]">{tpl.title}</h3>
              </div>
              <div className="flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFC] px-3 py-2">
                <code className="truncate font-mono text-xs text-[#475569]">{tpl.template_id}</code>
                <button
                  type="button"
                  onClick={() => void copyTemplateId(tpl.template_id)}
                  className="inline-flex shrink-0 items-center gap-1 rounded px-2 py-1 text-xs font-medium text-[#0F766E] hover:bg-[#E6F6F4] cursor-pointer"
                >
                  {copiedId === tpl.template_id ? (
                    <>
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      Copy ID
                    </>
                  )}
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={showCreate}
        onClose={() => !creating && setShowCreate(false)}
        title="Create Checklist Template"
        description="Define ordered student tasks and any required supporting documents."
        maxWidth="max-w-2xl"
        footer={
          <>
            <Button variant="outline" onClick={() => setShowCreate(false)} disabled={creating}>
              Cancel
            </Button>
            <Button variant="primary" loading={creating} type="submit" form="create-tpl-form">
              Save template
            </Button>
          </>
        }
      >
        <form id="create-tpl-form" onSubmit={handleCreate} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Topic"
              required
              placeholder="e.g. admission, exam, scholarship"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
            <Input
              label="Template title"
              required
              placeholder="e.g. Exam Form Submission"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <Input
            label="Deadline note (optional)"
            placeholder="e.g. Submit before end of semester week 12"
            value={deadlineNote}
            onChange={(e) => setDeadlineNote(e.target.value)}
          />

          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-[#0F172A]">Tasks</span>
              <Button size="sm" variant="outline" onClick={addTask} iconLeft={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}>
                Add task
              </Button>
            </div>
            {tasks.map((item, idx) => (
              <div
                key={item.key}
                className="flex flex-col gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:flex-row sm:items-end"
              >
                <div className="flex-1 min-w-0">
                  <Input
                    label={`Task ${idx + 1}`}
                    required
                    placeholder="Action the student must complete"
                    value={item.task}
                    onChange={(e) =>
                      setTasks((prev) =>
                        prev.map((t) => (t.key === item.key ? { ...t, task: e.target.value } : t)),
                      )
                    }
                  />
                </div>
                <div className="flex-1 min-w-0">
                  <Input
                    label="Required document (optional)"
                    placeholder="e.g. Fee receipt"
                    value={item.required_doc}
                    onChange={(e) =>
                      setTasks((prev) =>
                        prev.map((t) =>
                          t.key === item.key ? { ...t, required_doc: e.target.value } : t,
                        ),
                      )
                    }
                  />
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={tasks.length === 1}
                  aria-label={`Remove task ${idx + 1}`}
                  onClick={() => removeTask(item.key)}
                  className="self-end"
                >
                  <Trash2 className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                </Button>
              </div>
            ))}
          </div>
        </form>
      </Dialog>
    </div>
  );
}
