import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  FileText,
  LifeBuoy,
  RefreshCw,
  ShieldAlert,
  ThumbsUp,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import type { StaffDashboardStats } from "../../lib/api";
import { formatDate, formatPercent } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, ErrorState, LoadingSkeleton, StatCard } from "../../components/ui/Card";

export function StaffDashboardScreen({
  onNavigate,
  isAdmin,
}: {
  onNavigate: (path: string) => void;
  isAdmin: boolean;
}) {
  const { staffRequest } = useAuth();
  const [stats, setStats] = useState<StaffDashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await staffRequest<StaffDashboardStats>("/api/admin/dashboard");
      setStats(data);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title={isAdmin ? "Operations Dashboard" : "Staff Dashboard"}
        subtitle="Live operational metrics calculated from database records with zero personally identifiable data exposed in aggregates."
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

      {loading && !stats && <LoadingSkeleton rows={5} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {stats && (
        <div className="space-y-6">
          {/* Primary ticket KPIs */}
          <section aria-label="Ticket metrics" className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
            <StatCard label="Total tickets" value={stats.ticket_counts.total} />
            <StatCard label="Open" value={stats.ticket_counts.open} tone="info" />
            <StatCard label="In review" value={stats.ticket_counts.in_review} tone="info" />
            <StatCard label="Resolved" value={stats.ticket_counts.resolved} tone="success" />
            <StatCard
              label="Sensitive open"
              value={stats.ticket_counts.sensitive_open}
              tone={stats.ticket_counts.sensitive_open > 0 ? "error" : "default"}
              icon={<ShieldAlert className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />}
            />
            <StatCard
              label="Aged tickets"
              value={stats.ticket_counts.aged_open}
              tone={stats.ticket_counts.aged_open > 0 ? "warning" : "default"}
              icon={<Clock className="h-4 w-4 text-[#D97706]" aria-hidden="true" />}
            />
          </section>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Answer quality */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#0F172A]">Answer quality</h2>
                <Badge tone="neutral">
                  <ThumbsUp className="h-3 w-3" aria-hidden="true" />
                  <span>{stats.answer_quality.thumbs_up} / {stats.answer_quality.thumbs_down}</span>
                </Badge>
              </div>
              <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">Total queries</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.answer_quality.total_queries}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">Unanswered</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.answer_quality.unanswered_count}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">Refusal rate</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {formatPercent(stats.answer_quality.refusal_rate)}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">Avg distance</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.answer_quality.avg_top_distance !== null
                      ? stats.answer_quality.avg_top_distance.toFixed(4)
                      : "—"}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">p50 latency</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.answer_quality.p50_latency_ms !== null
                      ? `${stats.answer_quality.p50_latency_ms.toFixed(0)} ms`
                      : "—"}
                  </dd>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <dt className="text-xs text-[#64748B]">p95 latency</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.answer_quality.p95_latency_ms !== null
                      ? `${stats.answer_quality.p95_latency_ms.toFixed(0)} ms`
                      : "—"}
                  </dd>
                </div>
              </dl>
            </Card>

            {/* Content upkeep */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#0F172A]">Content upkeep</h2>
                <button
                  type="button"
                  onClick={() => onNavigate("/staff/documents")}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
                >
                  Open documents
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <p className="text-xs text-[#64748B]">Documents</p>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-[#0F172A]">
                    {stats.content_upkeep.documents_total}
                  </p>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <p className="text-xs text-[#64748B]">Unverified sch.</p>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-[#D97706]">
                    {stats.content_upkeep.unverified_scholarships}
                  </p>
                </div>
                <div className="rounded-lg bg-[#F8FAFC] p-3">
                  <p className="text-xs text-[#64748B]">Flagged chunks</p>
                  <p className={`mt-1 text-lg font-semibold tabular-nums ${stats.content_upkeep.flagged_chunks_count > 0 ? "text-[#DC2626]" : "text-[#0F172A]"}`}>
                    {stats.content_upkeep.flagged_chunks_count}
                  </p>
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                  Scholarship deadlines (next 30 days)
                </h3>
                {stats.content_upkeep.deadlines_next_30_days.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No upcoming deadlines in the next 30 days.</p>
                ) : (
                  <ul className="divide-y divide-[#E2E8F0] rounded-lg border border-[#E2E8F0]">
                    {stats.content_upkeep.deadlines_next_30_days.map((d) => (
                      <li key={d.scholarship_id} className="flex items-center justify-between gap-2 px-3 py-2 text-xs">
                        <span className="truncate font-medium text-[#0F172A]">{d.name}</span>
                        <span className="shrink-0 text-[#B45309] font-medium tabular-nums">
                          {formatDate(d.deadline)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            {/* Knowledge gaps */}
            <Card className="space-y-3">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
                <h2 className="text-base font-semibold text-[#0F172A]">Knowledge gaps</h2>
              </div>
              {Object.keys(stats.knowledge_gaps).length === 0 ? (
                <p className="text-xs text-[#64748B]">No unanswered query gaps recorded yet.</p>
              ) : (
                <ul className="divide-y divide-[#E2E8F0]">
                  {Object.entries(stats.knowledge_gaps).map(([bucket, count]) => (
                    <li key={bucket} className="flex items-center justify-between gap-3 py-2 text-sm">
                      <span className="truncate font-mono text-xs text-[#334155]">{bucket}</span>
                      <Badge tone="warning">{count}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {/* Aggregate usage */}
            <Card className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#0F172A]">Usage breakdown</h2>
                <span className="text-xs text-[#64748B] tabular-nums">
                  Checklist completion: {formatPercent(stats.aggregate_usage.checklist_completion_rate)}
                </span>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Queries by language
                  </h3>
                  {Object.keys(stats.aggregate_usage.queries_by_language).length === 0 ? (
                    <p className="text-xs text-[#64748B]">No queries logged.</p>
                  ) : (
                    <ul className="space-y-1 text-xs">
                      {Object.entries(stats.aggregate_usage.queries_by_language).map(([k, v]) => (
                        <li key={k} className="flex justify-between rounded bg-[#F8FAFC] px-2.5 py-1.5">
                          <span className="font-medium text-[#334155]">{k}</span>
                          <span className="tabular-nums text-[#0F172A]">{v}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                    Queries by profile
                  </h3>
                  {Object.keys(stats.aggregate_usage.queries_by_profile).length === 0 ? (
                    <p className="text-xs text-[#64748B]">No queries logged.</p>
                  ) : (
                    <ul className="space-y-1 text-xs">
                      {Object.entries(stats.aggregate_usage.queries_by_profile).map(([k, v]) => (
                        <li key={k} className="flex justify-between rounded bg-[#F8FAFC] px-2.5 py-1.5">
                          <span className="font-medium text-[#334155]">{k}</span>
                          <span className="tabular-nums text-[#0F172A]">{v}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-2 border-t border-[#E2E8F0] pt-3">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onNavigate("/staff/tickets")}
                  iconLeft={<LifeBuoy className="h-3.5 w-3.5" aria-hidden="true" />}
                >
                  Triage tickets
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onNavigate("/staff/documents")}
                  iconLeft={<FileText className="h-3.5 w-3.5" aria-hidden="true" />}
                >
                  Manage documents
                </Button>
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
