import { Bookmark, Calendar, CheckCircle2, Clock, ExternalLink, ShieldCheck, X } from "lucide-react";
import type { ScholarshipMatch } from "../../lib/api";
import { formatDate, friendlySourceTitle, safeHttpUrl } from "../../lib/format";
import { Badge, StatusBadge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";

export function ScholarshipCard({
  scholarship,
  busyStatus,
  onSetStatus,
}: {
  scholarship: ScholarshipMatch;
  busyStatus?: string | null;
  onSetStatus: (id: string, status: "saved" | "applied" | "dismissed") => void;
}) {
  const safeUrl = safeHttpUrl(scholarship.apply_url);

  return (
    <Card className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="text-base font-semibold text-[#0F172A] leading-snug">
            {scholarship.name}
          </h3>
          {scholarship.provider && (
            <p className="mt-0.5 text-xs font-medium text-[#64748B]">{scholarship.provider}</p>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone="success">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Verified</span>
          </Badge>
          {scholarship.closes_soon && (
            <Badge tone="warning">
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Closes soon</span>
            </Badge>
          )}
          {scholarship.saved_status && <StatusBadge status={scholarship.saved_status} />}
        </div>
      </div>

      {scholarship.description && (
        <p className="text-sm leading-relaxed text-[#334155]">{scholarship.description}</p>
      )}

      <div className="space-y-1.5 rounded-lg bg-[#F8FAFC] p-3 text-xs text-[#475569]">
        <div className="flex items-center gap-1.5">
          <Calendar className="h-3.5 w-3.5 text-[#64748B] shrink-0" aria-hidden="true" />
          <span>
            Deadline:{" "}
            <strong className="text-[#0F172A]">
              {scholarship.deadline ? formatDate(scholarship.deadline) : "Not specified"}
            </strong>
          </span>
        </div>
        {scholarship.match_reasons.length > 0 && (
          <p className="leading-relaxed">
            <span className="font-semibold text-[#0F172A]">Eligibility match:</span>{" "}
            {scholarship.match_reasons.join(" · ")}
          </p>
        )}
        {scholarship.source_filename && (
          <p className="text-[11px] text-[#64748B]">
            Source: {friendlySourceTitle(scholarship.source_filename, "scholarship")}
            {scholarship.source_page ? ` (Page ${scholarship.source_page})` : ""}
          </p>
        )}
      </div>

      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-3">
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant={scholarship.saved_status === "saved" ? "navy" : "outline"}
            loading={busyStatus === "saved"}
            onClick={() => onSetStatus(scholarship.scholarship_id, "saved")}
            iconLeft={<Bookmark className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Save
          </Button>
          <Button
            size="sm"
            variant={scholarship.saved_status === "applied" ? "primary" : "outline"}
            loading={busyStatus === "applied"}
            onClick={() => onSetStatus(scholarship.scholarship_id, "applied")}
            iconLeft={<CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Applied
          </Button>
          <Button
            size="sm"
            variant="ghost"
            loading={busyStatus === "dismissed"}
            onClick={() => onSetStatus(scholarship.scholarship_id, "dismissed")}
            iconLeft={<X className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Dismiss
          </Button>
        </div>

        {safeUrl && (
          <a
            href={safeUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[34px] items-center gap-1 text-xs font-medium text-[#0F766E] hover:underline"
          >
            <span>Official link</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        )}
      </div>
    </Card>
  );
}
