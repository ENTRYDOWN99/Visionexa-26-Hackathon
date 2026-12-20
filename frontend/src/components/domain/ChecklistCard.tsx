import { Check, FileText } from "lucide-react";
import type { ChecklistView } from "../../lib/api";
import { Badge } from "../ui/Badge";
import { Card } from "../ui/Card";
import { ProgressBar } from "../ui/ProgressBar";

export function ChecklistCard({
  checklist,
  togglingItemId,
  onToggle,
}: {
  checklist: ChecklistView;
  togglingItemId: string | null;
  onToggle: (checklistId: string, itemId: string, done: boolean) => void;
}) {
  const isComplete = checklist.total > 0 && checklist.completed === checklist.total;

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-[#0F172A]">{checklist.title}</h3>
            <Badge tone="info" className="capitalize">
              {checklist.topic}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-[#64748B] tabular-nums">
            {checklist.completed} of {checklist.total} completed ({Math.round(checklist.progress_pct)}%)
          </p>
        </div>
        {isComplete && <Badge tone="success">Complete</Badge>}
      </div>

      <ProgressBar
        value={checklist.progress_pct}
        tone={isComplete ? "success" : "indigo"}
        label={`${checklist.title} progress`}
      />

      <ul className="divide-y divide-[#E2E8F0] rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]">
        {checklist.items.map((item) => {
          const busy = togglingItemId === item.item_id;
          return (
            <li key={item.item_id}>
              <button
                type="button"
                role="checkbox"
                aria-checked={item.done}
                disabled={busy}
                onClick={() => onToggle(checklist.checklist_id, item.item_id, !item.done)}
                className="flex min-h-[48px] w-full items-start gap-3 px-3.5 py-3 text-left transition-colors hover:bg-white cursor-pointer disabled:opacity-60"
              >
                <span
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border transition-colors ${
                    item.done
                      ? "border-[#15803D] bg-[#15803D] text-white"
                      : "border-[#94A3B8] bg-white"
                  }`}
                  aria-hidden="true"
                >
                  {item.done && <Check className="h-3.5 w-3.5" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span
                    className={`block text-sm leading-snug ${
                      item.done ? "text-[#64748B] line-through" : "text-[#0F172A]"
                    }`}
                  >
                    {item.task}
                  </span>
                  {item.required_doc && (
                    <span className="mt-1 inline-flex items-center gap-1 text-xs text-[#64748B]">
                      <FileText className="h-3 w-3 shrink-0" aria-hidden="true" />
                      <span>Required: {item.required_doc}</span>
                    </span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
