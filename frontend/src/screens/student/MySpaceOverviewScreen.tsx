import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Bookmark, CheckSquare, LifeBuoy, MessageSquare } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import type { StudentOverview } from "../../lib/api";
import { formatDate, formatDateTime } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton, StatCard } from "../../components/ui/Card";
import { ProgressBar } from "../../components/ui/ProgressBar";

export function MySpaceOverviewScreen({ onNavigate }: { onNavigate: (path: string) => void }) {
  const { studentRequest } = useAuth();
  const [data, setData] = useState<StudentOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const ov = await studentRequest<StudentOverview>("/api/student/overview");
      setData(ov);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [studentRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title="Overview"
        subtitle="Your personal summary of requests, active checklists, and saved scholarships."
        actions={
          <Button
            variant="primary"
            size="sm"
            onClick={() => onNavigate("/student/chat")}
            iconLeft={<MessageSquare className="h-4 w-4" aria-hidden="true" />}
          >
            Ask AI Assistant
          </Button>
        }
      />

      {loading && <LoadingSkeleton rows={4} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && data && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
            <StatCard
              label="Open requests"
              value={data.ticket_counts.open}
              sublabel={`${data.ticket_counts.resolved} resolved · ${data.ticket_counts.total} total`}
              tone="info"
              icon={<LifeBuoy className="h-4 w-4" aria-hidden="true" />}
            />
            <StatCard
              label="Active checklists"
              value={data.checklists.length}
              sublabel="Track step-by-step progress"
              icon={<CheckSquare className="h-4 w-4" aria-hidden="true" />}
            />
            <StatCard
              label="Saved scholarships"
              value={data.saved_scholarships.length}
              sublabel="Saved or marked applied"
              tone="success"
              icon={<Bookmark className="h-4 w-4" aria-hidden="true" />}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Recently updated requests */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#0F172A]">Open requests</h2>
                <button
                  type="button"
                  onClick={() => onNavigate("/student/requests")}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
                >
                  View all
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
              {data.open_tickets.length === 0 ? (
                <EmptyState
                  title="No open requests"
                  description="Questions escalated to college staff will appear here."
                />
              ) : (
                <ul className="divide-y divide-[#E2E8F0]">
                  {data.open_tickets.slice(0, 5).map((t) => (
                    <li key={t.ticket_id} className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-[#0F2A33]">
                          {t.public_code}
                        </span>
                        <StatusBadge status={t.status} />
                      </div>
                      <p className="line-clamp-2 text-sm text-[#334155]">{t.question}</p>
                      <p className="text-[11px] text-[#64748B]">
                        Updated {formatDateTime(t.updated_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Saved scholarships & checklists */}
            <div className="space-y-5">
              <Card className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#0F172A]">Checklist progress</h2>
                  <button
                    type="button"
                    onClick={() => onNavigate("/student/checklists")}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
                  >
                    Open checklists
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
                {data.checklists.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No checklists started yet.</p>
                ) : (
                  <div className="space-y-3">
                    {data.checklists.slice(0, 4).map((cl) => (
                      <div key={cl.checklist_id} className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="truncate font-medium text-[#0F172A]">{cl.title}</span>
                          <span className="shrink-0 tabular-nums text-[#64748B]">
                            {cl.completed}/{cl.total}
                          </span>
                        </div>
                        <ProgressBar value={cl.progress_pct} label={`${cl.title} progress`} />
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[#0F172A]">Saved scholarships</h2>
                  <button
                    type="button"
                    onClick={() => onNavigate("/student/scholarships")}
                    className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
                  >
                    Browse all
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
                {data.saved_scholarships.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No saved scholarships yet.</p>
                ) : (
                  <ul className="divide-y divide-[#E2E8F0]">
                    {data.saved_scholarships.slice(0, 4).map((s) => (
                      <li key={s.scholarship_id} className="flex items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-[#0F172A]">{s.name}</p>
                          <p className="text-[11px] text-[#64748B]">
                            Deadline: {s.deadline ? formatDate(s.deadline) : "N/A"}
                          </p>
                        </div>
                        {s.saved_status && <StatusBadge status={s.saved_status} />}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
