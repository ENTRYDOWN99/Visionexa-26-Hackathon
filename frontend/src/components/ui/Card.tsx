import type { ReactNode } from "react";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { Button } from "./Button";

export function Card({
  children,
  className = "",
  padded = true,
}: {
  children: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <div
      className={`min-w-0 rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.03),0_2px_8px_-2px_rgba(15,23,42,0.03)] ${
        padded ? "p-4 sm:p-5" : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

export function StatCard({
  label,
  value,
  sublabel,
  tone = "default",
  icon,
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  tone?: "default" | "warning" | "error" | "success" | "info";
  icon?: ReactNode;
}) {
  const accent: Record<string, string> = {
    default: "text-[#0F172A]",
    info: "text-[#0F766E]",
    success: "text-[#15803D]",
    warning: "text-[#D97706]",
    error: "text-[#DC2626]",
  };
  const topBar: Record<string, string> = {
    default: "bg-slate-200",
    info: "bg-[#0F766E]",
    success: "bg-[#15803D]",
    warning: "bg-[#D97706]",
    error: "bg-[#DC2626]",
  };
  const iconBg: Record<string, string> = {
    default: "bg-slate-100 text-[#475569]",
    info: "bg-[#E6F6F4] text-[#0F766E]",
    success: "bg-emerald-50 text-[#15803D]",
    warning: "bg-amber-50 text-[#D97706]",
    error: "bg-red-50 text-[#DC2626]",
  };
  return (
    <Card className="relative flex flex-col justify-between gap-2 overflow-hidden">
      <span className={`absolute inset-x-0 top-0 h-[3px] ${topBar[tone]}`} aria-hidden="true" />
      <div className="flex items-start justify-between gap-2 pt-0.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">{label}</span>
        {icon && (
          <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${iconBg[tone]}`}>
            {icon}
          </span>
        )}
      </div>
      <div className={`text-2xl font-bold tracking-tight tabular-nums ${accent[tone]}`}>
        {value}
      </div>
      {sublabel && <p className="text-xs text-[#64748B]">{sublabel}</p>}
    </Card>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] bg-white px-4 py-10 text-center sm:px-6">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-lg bg-[#E6F6F4] text-[#0F2A33]">
        {icon ?? <Inbox className="h-5 w-5" aria-hidden="true" />}
      </div>
      <h3 className="text-sm font-semibold text-[#0F172A]">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[#64748B] sm:text-sm">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-xl border border-red-200 bg-red-50/70 p-4 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3 min-w-0">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#DC2626]" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[#991B1B]">{title}</p>
          <p className="mt-0.5 text-xs text-[#7F1D1D] break-words">{message}</p>
        </div>
      </div>
      {onRetry && (
        <Button
          variant="outline"
          size="sm"
          onClick={onRetry}
          iconLeft={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Retry
        </Button>
      )}
    </div>
  );
}

export function LoadingSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-20 animate-pulse rounded-xl border border-[#E2E8F0] bg-white p-4"
        >
          <div className="h-3 w-1/3 rounded bg-slate-200" />
          <div className="mt-3 h-3 w-3/4 rounded bg-slate-100" />
          <div className="mt-2 h-3 w-1/2 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}
