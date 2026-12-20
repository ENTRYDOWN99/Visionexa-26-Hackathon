import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { HelpCircle, Info, Plus, RefreshCw, Search, ShieldCheck, Trash2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { AdminFaq } from "../../lib/api";
import { DOC_LANGUAGES } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { ConfirmationDialog, Dialog } from "../../components/ui/Dialog";
import { Input, Select, Textarea } from "../../components/ui/Input";

export function FaqsManageScreen({ isAdmin }: { isAdmin: boolean }) {
  const { staffRequest } = useAuth();
  const toast = useToast();
  const [rows, setRows] = useState<AdminFaq[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [verFilter, setVerFilter] = useState("all");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<AdminFaq | null>(null);

  // Create modal
  const [showCreate, setShowCreate] = useState(false);
  const [language, setLanguage] = useState("en");
  const [question, setQuestion] = useState("");
  const [answerSimple, setAnswerSimple] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setRows(await staffRequest<AdminFaq[]>("/api/admin/faqs"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((f) => {
      if (verFilter === "verified" && !f.verified_by) return false;
      if (verFilter === "unverified" && f.verified_by) return false;
      if (!q) return true;
      return f.question.toLowerCase().includes(q) || f.answer_simple.toLowerCase().includes(q);
    });
  }, [rows, search, verFilter]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim() || !answerSimple.trim()) return;
    setCreating(true);
    try {
      await staffRequest("/api/admin/faqs", {
        method: "POST",
        body: JSON.stringify({
          language,
          question: question.trim(),
          answer_simple: answerSimple.trim(),
        }),
      });
      toast.success("FAQ created", "Verify it to index into student Q&A.");
      setShowCreate(false);
      setQuestion("");
      setAnswerSimple("");
      await load();
    } catch (err) {
      toast.error("Could not create FAQ", (err as Error).message);
    } finally {
      setCreating(false);
    }
  };

  const handleVerify = async (faq: AdminFaq) => {
    setBusyId(faq.faq_id);
    try {
      const res = await staffRequest<{ faq_id: string; verified_by: string }>(
        `/api/admin/faqs/${encodeURIComponent(faq.faq_id)}/verify`,
        { method: "POST" },
      );
      setRows((prev) =>
        prev.map((f) => (f.faq_id === faq.faq_id ? { ...f, verified_by: res.verified_by } : f)),
      );
      toast.success("FAQ verified & indexed", "Now searchable under category 'faq'.");
    } catch (err) {
      toast.error("Verification failed", (err as Error).message);
    } finally {
      setBusyId(null);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setBusyId(deleteTarget.faq_id);
    try {
      await staffRequest(`/api/admin/faqs/${encodeURIComponent(deleteTarget.faq_id)}`, {
        method: "DELETE",
      });
      setRows((prev) => prev.filter((f) => f.faq_id !== deleteTarget.faq_id));
      toast.success("FAQ deleted", "Vector removed from search index.");
      setDeleteTarget(null);
    } catch (err) {
      toast.error("Delete failed", (err as Error).message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="FAQ Management"
        subtitle="Curate verified simple-language answers. FAQs are indexed for student Q&A only after verification."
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
            <Button
              variant="primary"
              size="sm"
              onClick={() => setShowCreate(true)}
              iconLeft={<Plus className="h-4 w-4" aria-hidden="true" />}
            >
              Create FAQ
            </Button>
          </>
        }
      />

      <div className="mb-4 flex items-start gap-2 rounded-lg border border-[#99F6E4] bg-[#E6F6F4]/60 px-3.5 py-2.5 text-xs text-[#0F2A33]">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0F766E]" aria-hidden="true" />
        <span>
          Every verified FAQ is automatically embedded into Chroma under <code>category="faq"</code> with <code>state="active"</code>. Unverified entries are never returned to students.
        </span>
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <div className="sm:col-span-2 relative">
          <Input
            label="Search FAQs"
            placeholder="Question or answer keyword…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
          <Search
            className="pointer-events-none absolute left-3 top-[38px] h-4 w-4 text-[#94A3B8]"
            aria-hidden="true"
          />
        </div>
        <Select label="Status" value={verFilter} onChange={(e) => setVerFilter(e.target.value)}>
          <option value="all">All FAQs</option>
          <option value="verified">Verified (indexed)</option>
          <option value="unverified">Pending verification</option>
        </Select>
      </div>

      {loading && rows.length === 0 && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && filtered.length === 0 && (
        <EmptyState
          icon={<HelpCircle className="h-5 w-5" aria-hidden="true" />}
          title="No FAQs found"
          description={rows.length === 0 ? "Create a verified FAQ entry to help answer frequent student questions." : "Try clearing your filters."}
        />
      )}

      {!loading && !error && filtered.length > 0 && (
        <div className="space-y-3">
          {filtered.map((faq) => (
            <Card key={faq.faq_id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                    <Badge tone="info" className="uppercase">{faq.language}</Badge>
                    {faq.verified_by ? (
                      <Badge tone="success">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Verified & Indexed</span>
                      </Badge>
                    ) : (
                      <Badge tone="warning">Pending verification</Badge>
                    )}
                  </div>
                  <h3 className="text-sm font-semibold text-[#0F172A] sm:text-base">{faq.question}</h3>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {!faq.verified_by && (
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={busyId === faq.faq_id}
                      onClick={() => void handleVerify(faq)}
                    >
                      Verify & Index
                    </Button>
                  )}
                  {isAdmin && (
                    <Button
                      size="sm"
                      variant="outline"
                      aria-label={`Delete FAQ ${faq.question}`}
                      onClick={() => setDeleteTarget(faq)}
                    >
                      <Trash2 className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                    </Button>
                  )}
                </div>
              </div>
              <p className="whitespace-pre-wrap break-words rounded-lg bg-[#F8FAFC] p-3 text-sm leading-relaxed text-[#334155]">
                {faq.answer_simple}
              </p>
              {faq.verified_by && (
                <p className="text-[11px] text-[#64748B]">Verified by {faq.verified_by}</p>
              )}
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={showCreate}
        onClose={() => !creating && setShowCreate(false)}
        title="Create FAQ"
        description="Write a clear, concise answer. It will be indexed for student Q&A once verified."
        footer={
          <>
            <Button variant="outline" onClick={() => setShowCreate(false)} disabled={creating}>
              Cancel
            </Button>
            <Button variant="primary" loading={creating} type="submit" form="create-faq-form">
              Save FAQ
            </Button>
          </>
        }
      >
        <form id="create-faq-form" onSubmit={handleCreate} className="space-y-3.5">
          <Select label="Language" value={language} onChange={(e) => setLanguage(e.target.value)}>
            {DOC_LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </Select>
          <Input
            label="Question"
            required
            placeholder="e.g. What is the passing percentage?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <Textarea
            label="Simple-language verified answer"
            required
            rows={4}
            value={answerSimple}
            onChange={(e) => setAnswerSimple(e.target.value)}
            placeholder="Write the exact factual answer students should see…"
          />
        </form>
      </Dialog>

      <ConfirmationDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => void confirmDelete()}
        loading={Boolean(deleteTarget && busyId === deleteTarget.faq_id)}
        destructive
        title="Delete FAQ entry?"
        description="This removes the FAQ from the database and immediately deletes its vector from student search."
        confirmLabel="Delete FAQ"
      />
    </div>
  );
}
