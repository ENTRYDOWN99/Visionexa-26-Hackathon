import { RefreshCw, X } from "lucide-react";
import type { IngestJob } from "../../lib/api";
import { formatDateTime } from "../../lib/format";
import { StatusBadge } from "../ui/Badge";
import { ProgressBar } from "../ui/ProgressBar";

export function IngestionJobCard({
  job,
  onRefresh,
  onDismiss,
}: {
  job: IngestJob;
  onRefresh?: () => void;
  onDismiss?: () => void;
}) {
  const tone =
    job.status === "failed"
      ? "error"
      : job.status === "ready"
        ? "success"
        : "indigo";

  return (
    <div className="rounded-lg border border-[#E2E8F0] bg-white p-3.5 space-y-2.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold text-[#0F172A]">{job.job_id}</span>
            <StatusBadge status={job.status} />
            <span className="text-xs text-[#64748B]">
              doc <code className="text-[#334155]">{job.doc_id}</code> · v{job.version}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#475569]">{job.message}</p>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              aria-label="Refresh job status"
              className="flex h-8 w-8 items-center justify-center rounded-md text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A] cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
          {onDismiss && (job.status === "ready" || job.status === "failed") && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label="Remove job from panel"
              className="flex h-8 w-8 items-center justify-center rounded-md text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      <ProgressBar value={job.progress_pct} tone={tone} label={`Job ${job.job_id} progress`} />

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#64748B] tabular-nums">
        <span>Progress: {Math.round(job.progress_pct)}%</span>
        <span>Reused chunks: {job.reused_chunks}</span>
        <span>Embedded chunks: {job.embedded_chunks}</span>
        <span>Started: {formatDateTime(job.started_at ?? job.created_at)}</span>
      </div>

      {job.error && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#991B1B] break-words">
          <strong>Error:</strong> {job.error}
        </div>
      )}
    </div>
  );
}
