import { useState } from "react";
import { ChevronDown, ChevronUp, FileText } from "lucide-react";
import type { SourceRef } from "../../lib/api";
import { cleanStudentSnippet, friendlySourceTitle } from "../../lib/format";
import { Badge } from "../ui/Badge";

export function SourceCitationCard({
  source,
  index,
  defaultExpanded = false,
}: {
  source: SourceRef;
  index?: number;
  defaultExpanded?: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const displayTitle = friendlySourceTitle(source.filename, source.category);
  const displayText = cleanStudentSnippet(source.snippet);

  return (
    <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left hover:bg-slate-100/70 transition-colors rounded-lg cursor-pointer"
      >
        <div className="flex min-w-0 flex-1 items-center gap-2.5">
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-white border border-[#E2E8F0] text-[#0F2A33]">
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
            <p className="truncate text-xs font-semibold text-[#0F172A] sm:text-sm">
              {index !== undefined ? `${index}. ` : ""}
              {displayTitle}
            </p>
            {source.page > 0 && <Badge tone="neutral">Page {source.page}</Badge>}
          </div>
        </div>
        <span className="shrink-0 text-[#64748B]">
          {expanded ? <ChevronUp className="h-4 w-4" aria-hidden="true" /> : <ChevronDown className="h-4 w-4" aria-hidden="true" />}
        </span>
      </button>

      {expanded && (
        <div className="border-t border-[#E2E8F0] bg-white px-3.5 py-3 rounded-b-lg">
          <pre className="whitespace-pre-wrap break-words font-sans text-xs leading-relaxed text-[#1E293B] sm:text-sm">
            {displayText || source.snippet}
          </pre>
        </div>
      )}
    </div>
  );
}
