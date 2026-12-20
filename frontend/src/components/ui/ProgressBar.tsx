export function ProgressBar({
  value,
  max = 100,
  label,
  tone = "indigo",
}: {
  value: number;
  max?: number;
  label?: string;
  tone?: "indigo" | "success" | "warning" | "error";
}) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const fill: Record<string, string> = {
    indigo: "bg-[#0F766E]",
    success: "bg-[#15803D]",
    warning: "bg-[#D97706]",
    error: "bg-[#DC2626]",
  };
  return (
    <div
      role="progressbar"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label ?? "Progress"}
      className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
    >
      <div
        className={`h-full rounded-full transition-[width] duration-300 ${fill[tone]}`}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}
