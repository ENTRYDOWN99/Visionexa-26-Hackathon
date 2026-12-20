import { useCallback, useEffect, useState } from "react";
import { ArrowRight, BookOpen, Calendar, CheckCircle2, FileText, RefreshCw } from "lucide-react";
import { apiRequest, type PublicDocument } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";

export function PublishedDocsScreen({
  onAskCategory,
}: {
  onAskCategory: (category: string) => void;
}) {
  const [docs, setDocs] = useState<PublicDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await apiRequest<PublicDocument[]>("/api/documents");
      setDocs(list);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title="Available Documents"
        subtitle="Approved, published institutional guides currently indexed for student Q&A. Draft or archived files are never shown here."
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

      {loading && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && docs.length === 0 && (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" aria-hidden="true" />}
          title="No published documents yet"
          description="Once college administrators publish syllabi, notices, or guides, they appear here."
        />
      )}

      {!loading && !error && docs.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {docs.map((doc, idx) => (
            <Card key={`${doc.title}-${idx}`} className="card-interactive flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#E6F6F4] text-[#0F766E]">
                    <FileText className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <Badge tone="success">
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Live</span>
                  </Badge>
                </div>

                <div>
                  <h2 className="text-base font-semibold text-[#0F2A33]">{doc.title}</h2>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[#64748B]">
                    <Badge tone="neutral" className="capitalize">{doc.category}</Badge>
                    <span className="tabular-nums">{doc.sections} sections indexed</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 border-t border-[#E2E8F0] pt-3">
                <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
                  <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                  {formatDate(doc.updated_at)}
                </span>
                <button
                  type="button"
                  onClick={() => onAskCategory(doc.category)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#0F766E] hover:text-[#EA580C] transition-colors cursor-pointer"
                >
                  Ask about this
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
