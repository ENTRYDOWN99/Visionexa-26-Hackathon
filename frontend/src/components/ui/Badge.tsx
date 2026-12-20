import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Clock,
  FileEdit,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { STATUS_LABELS } from "../../lib/format";

export type BadgeTone = "neutral" | "success" | "warning" | "error" | "info" | "navy" | "accent";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  success: "bg-emerald-50 text-[#15803D] border-emerald-200",
  warning: "bg-amber-50 text-[#B45309] border-amber-200",
  error: "bg-red-50 text-[#DC2626] border-red-200",
  info: "bg-[#E6F6F4] text-[#0F766E] border-[#99F6E4]",
  navy: "bg-[#0F2A33] text-white border-[#0F2A33]",
  accent: "bg-[#FFF7ED] text-[#C2410C] border-[#FED7AA]",
};

export function Badge({
  tone = "neutral",
  children,
  className = "",
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  const label = STATUS_LABELS[s] ?? status;

  switch (s) {
    case "active":
    case "resolved":
    case "ready":
    case "applied":
    case "verified":
      return (
        <Badge tone="success">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{label}</span>
        </Badge>
      );
    case "in_review":
    case "processing":
      return (
        <Badge tone="info">
          {s === "processing" ? (
            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
          ) : (
            <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          )}
          <span>{label}</span>
        </Badge>
      );
    case "open":
    case "draft":
    case "queued":
      return (
        <Badge tone={s === "draft" ? "warning" : "info"}>
          {s === "draft" ? (
            <FileEdit className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          ) : (
            <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          )}
          <span>{label}</span>
        </Badge>
      );
    case "failed":
    case "blocked":
      return (
        <Badge tone="error">
          <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{label}</span>
        </Badge>
      );
    case "archived":
    case "dismissed":
      return (
        <Badge tone="neutral">
          <Archive className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{label}</span>
        </Badge>
      );
    case "saved":
      return <Badge tone="navy">{label}</Badge>;
    default:
      return <Badge tone="neutral">{label}</Badge>;
  }
}

export function ConfidenceBadge({
  confidence,
  isSensitive = false,
}: {
  confidence: "high" | "low" | "none";
  isSensitive?: boolean;
}) {
  if (isSensitive) {
    return (
      <Badge tone="error">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>Sensitive — Escalated</span>
      </Badge>
    );
  }
  if (confidence === "high") {
    return (
      <Badge tone="success">
        <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>High confidence</span>
      </Badge>
    );
  }
  if (confidence === "low") {
    return (
      <Badge tone="warning">
        <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>Low confidence — Verify</span>
      </Badge>
    );
  }
  return (
    <Badge tone="error">
      <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>No reliable source</span>
    </Badge>
  );
}

export function RoleBadge({ role }: { role: "student" | "staff" | "admin" }) {
  const tone: BadgeTone = role === "admin" ? "navy" : role === "staff" ? "info" : "neutral";
  const label = role === "admin" ? "Administrator" : role === "staff" ? "Staff" : "Student";
  return <Badge tone={tone}>{label}</Badge>;
}
