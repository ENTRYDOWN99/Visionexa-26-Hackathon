import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Calendar, Search, ShieldAlert, Tag } from "lucide-react";
import { ApiError, apiRequest, type TicketView } from "../../lib/api";
import { formatDateTime, REASON_LABELS } from "../../lib/format";
import { TicketTimeline } from "../../components/domain/TicketTimeline";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge, StatusBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState } from "../../components/ui/Card";
import { Input } from "../../components/ui/Input";

export function TrackTicketScreen({ initialCode = "" }: { initialCode?: string }) {
  const [code, setCode] = useState(initialCode);
  const [loading, setLoading] = useState(false);
  const [ticket, setTicket] = useState<TicketView | null>(null);
  const [error, setError] = useState<{ title: string; message: string } | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const lookup = useCallback(async (raw: string) => {
    const cleaned = raw.trim().toUpperCase();
    if (!cleaned) {
      setValidationError("Enter a ticket tracking code (for example, TKT-ABCD-EFGH).");
      return;
    }
    if (cleaned.length < 4) {
      setValidationError("That tracking code looks too short.");
      return;
    }
    setValidationError(null);
    setError(null);
    setLoading(true);
    setTicket(null);
    try {
      const data = await apiRequest<TicketView>(
        `/api/tickets/track/${encodeURIComponent(cleaned)}`,
      );
      setTicket(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError({
          title: "Ticket not found",
          message: `No support ticket matched code "${cleaned}". Double-check the code and try again.`,
        });
      } else {
        setError({
          title: "Unable to look up ticket",
          message: (err as Error).message,
        });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (initialCode) {
      setCode(initialCode);
      void lookup(initialCode);
    }
  }, [initialCode, lookup]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void lookup(code);
  };

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Track Ticket"
        subtitle="Check the current status and staff replies using your public tracking code. No login or personal profile data is exposed."
      />

      <Card className="mb-6">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1 min-w-0">
            <Input
              label="Public tracking code"
              placeholder="e.g. TKT-ABCD-EFGH"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              error={validationError ?? undefined}
              className="font-mono uppercase"
              autoComplete="off"
            />
          </div>
          <Button
            type="submit"
            loading={loading}
            iconLeft={<Search className="h-4 w-4" aria-hidden="true" />}
            className="w-full sm:w-auto"
          >
            Track status
          </Button>
        </form>
      </Card>

      {error && <ErrorState title={error.title} message={error.message} onRetry={() => void lookup(code)} />}

      {!loading && !error && !ticket && (
        <EmptyState
          title="Enter your ticket code above"
          description="Whenever you click 'Talk to Staff' from the Help Chat, we issue a unique tracking code like TKT-ABCD-EFGH."
        />
      )}

      {ticket && (
        <div className="space-y-5">
          <Card className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-[#64748B]">
                  Ticket reference
                </p>
                <h2 className="mt-0.5 font-mono text-lg font-semibold text-[#0F172A]">
                  {ticket.public_code}
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {ticket.is_sensitive && (
                  <Badge tone="error">
                    <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Priority</span>
                  </Badge>
                )}
                <StatusBadge status={ticket.status} />
              </div>
            </div>

            <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-[#475569]">
              <span className="inline-flex items-center gap-1.5">
                <Tag className="h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
                Reason: <strong className="text-[#0F172A]">{REASON_LABELS[ticket.reason] ?? ticket.reason}</strong>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
                Submitted: <strong className="text-[#0F172A]">{formatDateTime(ticket.created_at)}</strong>
              </span>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                Description
              </h3>
              <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-relaxed text-[#0F172A]">
                {ticket.question}
              </p>
            </div>
          </Card>

          <Card className="space-y-4">
            <h3 className="text-base font-semibold text-[#0F172A]">
              Activity timeline ({ticket.events.length})
            </h3>
            <TicketTimeline events={ticket.events} />
          </Card>
        </div>
      )}
    </div>
  );
}
