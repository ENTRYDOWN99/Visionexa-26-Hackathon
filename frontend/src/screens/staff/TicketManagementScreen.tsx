import { useCallback, useEffect, useMemo, useState } from "react";
import { Clock, LifeBuoy, RefreshCw, Search, Send, ShieldAlert } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { TicketView } from "../../lib/api";
import { formatDateTime, REASON_LABELS } from "../../lib/format";
import { TicketTimeline } from "../../components/domain/TicketTimeline";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge, StatusBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { Input, Select, Textarea } from "../../components/ui/Input";

export function TicketManagementScreen() {
  const { staffRequest } = useAuth();
  const toast = useToast();
  const [tickets, setTickets] = useState<TicketView[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Staff update form state
  const [assignee, setAssignee] = useState("");
  const [replyBody, setReplyBody] = useState("");
  const [updating, setUpdating] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = statusFilter !== "all" ? `?status_filter=${encodeURIComponent(statusFilter)}` : "";
      const list = await staffRequest<TicketView[]>(`/api/admin/tickets${qs}`);
      setTickets(list);
      setSelectedId((prev) => (prev && list.some((t) => t.ticket_id === prev) ? prev : list[0]?.ticket_id ?? null));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest, statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = tickets.filter((t) => {
      if (priorityFilter === "sensitive" && !t.is_sensitive) return false;
      if (priorityFilter === "aged" && !t.is_aged) return false;
      if (!q) return true;
      return (
        t.public_code.toLowerCase().includes(q) ||
        t.question.toLowerCase().includes(q) ||
        (t.assignee ?? "").toLowerCase().includes(q)
      );
    });
    // Sensitive first, then aged, then oldest unresolved
    return [...list].sort((a, b) => {
      if (a.is_sensitive !== b.is_sensitive) return a.is_sensitive ? -1 : 1;
      if (a.is_aged !== b.is_aged) return a.is_aged ? -1 : 1;
      return b.age_days - a.age_days;
    });
  }, [tickets, priorityFilter, search]);

  const selected = filtered.find((t) => t.ticket_id === selectedId) ?? null;

  useEffect(() => {
    if (selected) {
      setAssignee(selected.assignee ?? "");
      setReplyBody("");
    }
  }, [selected?.ticket_id]);

  const applyUpdate = async (newStatus?: "open" | "in_review" | "resolved") => {
    if (!selected) return;
    if (newStatus === "resolved" && !replyBody.trim()) {
      toast.warning("Reply required", "Please write a resolution reply before marking a ticket resolved.");
      return;
    }
    if (!newStatus && !replyBody.trim() && assignee.trim() === (selected.assignee ?? "")) {
      toast.info("Nothing to update", "Add a reply, change assignee, or choose a status transition.");
      return;
    }
    setUpdating(newStatus ?? "reply");
    try {
      const updated = await staffRequest<TicketView>(
        `/api/admin/tickets/${encodeURIComponent(selected.ticket_id)}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            reply_body: replyBody.trim() || null,
            new_status: newStatus ?? null,
            assignee: assignee.trim() || null,
          }),
        },
      );
      setTickets((prev) => prev.map((t) => (t.ticket_id === updated.ticket_id ? updated : t)));
      setReplyBody("");
      toast.success(newStatus ? `Ticket marked ${newStatus.replace("_", " ")}` : "Ticket updated");
    } catch (err) {
      toast.error("Update failed", (err as Error).message);
    } finally {
      setUpdating(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Ticket Management"
        subtitle="Sensitive escalations are pinned to the top, followed by aged tickets. Resolving a ticket requires a written reply."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void load()}
            loading={loading}
            iconLeft={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Refresh
          </Button>
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-4">
        <div className="sm:col-span-2 relative">
          <Input
            label="Search tickets"
            placeholder="Code, question keyword, or assignee…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
          <Search
            className="pointer-events-none absolute left-3 top-[38px] h-4 w-4 text-[#94A3B8]"
            aria-hidden="true"
          />
        </div>
        <Select label="Status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">All statuses</option>
          <option value="open">Open</option>
          <option value="in_review">In Review</option>
          <option value="resolved">Resolved</option>
        </Select>
        <Select label="Priority" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
          <option value="all">All priorities</option>
          <option value="sensitive">Sensitive only</option>
          <option value="aged">Aged only</option>
        </Select>
      </div>

      {loading && tickets.length === 0 && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && filtered.length === 0 && (
        <EmptyState
          icon={<LifeBuoy className="h-5 w-5" aria-hidden="true" />}
          title="No matching tickets"
          description="Try adjusting your search or status/priority filters."
        />
      )}

      {!error && filtered.length > 0 && (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Queue list */}
          <div className="space-y-2 lg:col-span-5">
            {filtered.map((t) => {
              const active = t.ticket_id === selectedId;
              return (
                <button
                  key={t.ticket_id}
                  type="button"
                  onClick={() => setSelectedId(t.ticket_id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                    t.is_sensitive
                      ? active
                        ? "border-[#DC2626] bg-red-50/70"
                        : "border-red-200 bg-red-50/30 hover:bg-red-50/60"
                      : active
                        ? "border-[#0F766E] bg-[#E6F6F4]/45"
                        : "border-[#E2E8F0] bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[#0F172A]">
                      {t.public_code}
                    </span>
                    <StatusBadge status={t.status} />
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {t.is_sensitive && (
                      <Badge tone="error">
                        <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                        <span>Sensitive</span>
                      </Badge>
                    )}
                    {t.is_aged && (
                      <Badge tone="warning">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        <span>Aged {t.age_days.toFixed(1)}d</span>
                      </Badge>
                    )}
                    <Badge tone="neutral">{REASON_LABELS[t.reason] ?? t.reason}</Badge>
                  </div>
                  <p className="mt-2 line-clamp-2 text-sm text-[#1E293B]">{t.question}</p>
                  <p className="mt-1.5 text-[11px] text-[#64748B]">
                    Assignee: {t.assignee || "Unassigned"} · {formatDateTime(t.created_at)}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Ticket detail & editor */}
          <div className="lg:col-span-7">
            {selected && (
              <Card className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                  <div>
                    <h2 className="font-mono text-lg font-semibold text-[#0F172A]">
                      {selected.public_code}
                    </h2>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      Created {formatDateTime(selected.created_at)} · Language: {selected.language} · Age: {selected.age_days.toFixed(1)}d
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.is_sensitive && (
                      <Badge tone="error">
                        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Sensitive priority</span>
                      </Badge>
                    )}
                    <StatusBadge status={selected.status} />
                  </div>
                </div>

                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Student question
                  </h3>
                  <p className="whitespace-pre-wrap break-words rounded-lg bg-[#F8FAFC] p-3 text-sm leading-relaxed text-[#0F172A]">
                    {selected.question}
                  </p>
                  {selected.contact && (
                    <p className="text-xs text-[#475569]">
                      <strong>Contact provided:</strong> {selected.contact}
                    </p>
                  )}
                  {selected.ai_answer && (
                    <div className="rounded-lg border border-[#E2E8F0] bg-white p-3 text-xs text-[#475569]">
                      <strong className="text-[#0F172A]">Previous AI response:</strong>{" "}
                      {selected.ai_answer}
                    </div>
                  )}
                </div>

                {/* Staff actions */}
                <div className="space-y-3 border-t border-[#E2E8F0] pt-4">
                  <Input
                    label="Assignee"
                    value={assignee}
                    onChange={(e) => setAssignee(e.target.value)}
                    placeholder="e.g. Exam Office / faculty@college.edu"
                  />
                  <Textarea
                    label="Staff reply"
                    rows={3}
                    maxLength={2000}
                    value={replyBody}
                    onChange={(e) => setReplyBody(e.target.value)}
                    placeholder="Write an official response (required when marking Resolved)…"
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      loading={updating === "reply"}
                      disabled={updating !== null}
                      onClick={() => void applyUpdate()}
                      iconLeft={<Send className="h-3.5 w-3.5" aria-hidden="true" />}
                    >
                      Save reply / assignee
                    </Button>
                    {selected.status === "open" && (
                      <Button
                        variant="secondary"
                        size="sm"
                        loading={updating === "in_review"}
                        disabled={updating !== null}
                        onClick={() => void applyUpdate("in_review")}
                      >
                        Mark In Review
                      </Button>
                    )}
                    {selected.status !== "resolved" && (
                      <Button
                        variant="primary"
                        size="sm"
                        loading={updating === "resolved"}
                        disabled={updating !== null}
                        onClick={() => void applyUpdate("resolved")}
                      >
                        Resolve ticket
                      </Button>
                    )}
                  </div>
                </div>

                <div className="space-y-3 border-t border-[#E2E8F0] pt-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Activity timeline ({selected.events.length})
                  </h3>
                  <TicketTimeline events={selected.events} />
                </div>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
