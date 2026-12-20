import { useCallback, useEffect, useState, type FormEvent } from "react";
import { LifeBuoy, Send, ShieldAlert } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { TicketView } from "../../lib/api";
import { formatDateTime, REASON_LABELS } from "../../lib/format";
import { TicketTimeline } from "../../components/domain/TicketTimeline";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge, StatusBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { Textarea } from "../../components/ui/Input";

export function MyRequestsScreen() {
  const { studentRequest } = useAuth();
  const toast = useToast();
  const [tickets, setTickets] = useState<TicketView[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [replyBody, setReplyBody] = useState("");
  const [replying, setReplying] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await studentRequest<TicketView[]>("/api/student/tickets");
      setTickets(list);
      setSelectedId((prev) => prev ?? list[0]?.ticket_id ?? null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [studentRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  const selected = tickets.find((t) => t.ticket_id === selectedId) ?? null;

  const handleReply = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected || !replyBody.trim()) return;
    setReplying(true);
    try {
      const updated = await studentRequest<TicketView>(
        `/api/student/tickets/${encodeURIComponent(selected.ticket_id)}/reply`,
        {
          method: "POST",
          body: JSON.stringify({ body: replyBody.trim() }),
        },
      );
      setTickets((prev) => prev.map((t) => (t.ticket_id === updated.ticket_id ? updated : t)));
      setReplyBody("");
      toast.success("Reply sent");
    } catch (err) {
      toast.error("Could not send reply", (err as Error).message);
    } finally {
      setReplying(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="My Requests"
        subtitle="View and reply to support tickets linked to your My Space profile."
      />

      {loading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && tickets.length === 0 && (
        <EmptyState
          icon={<LifeBuoy className="h-5 w-5" aria-hidden="true" />}
          title="No requests linked yet"
          description="Submit a ticket using 'Talk to Staff' while signed in to My Space so it appears here."
        />
      )}

      {!loading && !error && tickets.length > 0 && (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Ticket list */}
          <div className="space-y-2 lg:col-span-5">
            {tickets.map((t) => {
              const active = t.ticket_id === selectedId;
              return (
                <button
                  key={t.ticket_id}
                  type="button"
                  onClick={() => setSelectedId(t.ticket_id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                    active
                      ? "border-[#0F766E] bg-[#E6F6F4]/40"
                      : "border-[#E2E8F0] bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[#0F2A33]">
                      {t.public_code}
                    </span>
                    <StatusBadge status={t.status} />
                  </div>
                  <p className="mt-1.5 line-clamp-2 text-sm text-[#0F172A]">{t.question}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-[#64748B]">
                    <span>{REASON_LABELS[t.reason] ?? t.reason}</span>
                    <span>·</span>
                    <span>{formatDateTime(t.updated_at)}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Selected ticket detail */}
          <div className="lg:col-span-7">
            {selected && (
              <Card className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                  <div>
                    <h2 className="font-mono text-base font-semibold text-[#0F172A]">
                      {selected.public_code}
                    </h2>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      Created {formatDateTime(selected.created_at)} · Last update {formatDateTime(selected.updated_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selected.is_sensitive && (
                      <Badge tone="error">
                        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Sensitive</span>
                      </Badge>
                    )}
                    <StatusBadge status={selected.status} />
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Original question
                  </h3>
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-relaxed text-[#0F172A]">
                    {selected.question}
                  </p>
                </div>

                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Conversation history
                  </h3>
                  <TicketTimeline events={selected.events} />
                </div>

                <form onSubmit={handleReply} className="space-y-3 border-t border-[#E2E8F0] pt-4">
                  <Textarea
                    label={selected.status === "resolved" ? "Reply to reopen this request" : "Add a reply"}
                    rows={3}
                    maxLength={2000}
                    value={replyBody}
                    onChange={(e) => setReplyBody(e.target.value)}
                    placeholder="Write a follow-up message for college staff…"
                  />
                  <div className="flex justify-end">
                    <Button
                      type="submit"
                      loading={replying}
                      disabled={!replyBody.trim()}
                      iconLeft={<Send className="h-4 w-4" aria-hidden="true" />}
                    >
                      Send reply
                    </Button>
                  </div>
                </form>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
