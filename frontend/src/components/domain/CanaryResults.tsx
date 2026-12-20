import { AlertTriangle, CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import type { CanaryResults as CanaryResultsType } from "../../lib/api";
import { Badge } from "../ui/Badge";

export function CanaryResults({ canary }: { canary: CanaryResultsType }) {
  const total = canary.total ?? 0;
  const passed = canary.passed ?? 0;
  const failed = canary.failed ?? 0;
  const blocked = Boolean(canary.blocked);
  const items = canary.items ?? [];

  if (total === 0 && !blocked && !canary.drift_warning) {
    return (
      <p className="text-xs text-[#64748B]">No canary test results recorded for this version.</p>
    );
  }

  return (
    <div className="space-y-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {blocked ? (
            <ShieldAlert className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
          )}
          <h4 className="text-sm font-semibold text-[#0F172A]">Canary quality gate</h4>
        </div>
        <Badge tone={blocked ? "error" : "success"}>
          {blocked ? "Publish blocked" : "Gate passed"}
        </Badge>
      </div>

      <div className="grid grid-cols-3 gap-2">
        <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
          <p className="text-[11px] text-[#64748B]">Total</p>
          <p className="text-lg font-semibold text-[#0F172A] tabular-nums">{total}</p>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
          <p className="text-[11px] text-[#64748B]">Passed</p>
          <p className="text-lg font-semibold text-[#15803D] tabular-nums">{passed}</p>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
          <p className="text-[11px] text-[#64748B]">Failed</p>
          <p className={`text-lg font-semibold tabular-nums ${failed > 0 ? "text-[#DC2626]" : "text-[#0F172A]"}`}>
            {failed}
          </p>
        </div>
      </div>

      {blocked && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#991B1B]">
          <strong>Publishing is blocked:</strong>{" "}
          {canary.block_reason || "This draft did not meet the canary quality threshold."}
        </div>
      )}

      {canary.drift_warning && (
        <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-[#92400E]">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D97706]" aria-hidden="true" />
          <span>{canary.drift_warning}</span>
        </div>
      )}

      {items.length > 0 && (
        <div className="thin-scroll overflow-x-auto rounded-lg border border-[#E2E8F0] bg-white">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
              <tr>
                <th className="px-3 py-2 font-semibold">ID</th>
                <th className="px-3 py-2 font-semibold">Query</th>
                <th className="px-3 py-2 font-semibold whitespace-nowrap">Exp p.</th>
                <th className="px-3 py-2 font-semibold whitespace-nowrap">Top dist</th>
                <th className="px-3 py-2 font-semibold whitespace-nowrap">Match</th>
                <th className="px-3 py-2 font-semibold">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="px-3 py-2 font-mono text-[11px] text-[#334155] whitespace-nowrap">
                    {item.id}
                  </td>
                  <td className="min-w-[180px] max-w-[320px] px-3 py-2 text-[#0F172A]">
                    <span className="line-clamp-2">{item.query ?? "—"}</span>
                  </td>
                  <td className="px-3 py-2 tabular-nums text-[#475569]">{item.expected_page ?? "—"}</td>
                  <td className="px-3 py-2 tabular-nums text-[#475569]">
                    {item.top_distance !== null && item.top_distance !== undefined
                      ? item.top_distance.toFixed(4)
                      : "—"}
                  </td>
                  <td className="px-3 py-2 text-[#475569] whitespace-nowrap">
                    {item.matched_by ?? "—"}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {item.passed ? (
                      <span className="inline-flex items-center gap-1 font-medium text-[#15803D]">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Pass
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 font-medium text-[#DC2626]">
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Fail
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
