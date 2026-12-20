import { useCallback, useEffect, useMemo, useState } from "react";
import { Award, BookOpen, FileText, HeartHandshake, Search } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { cleanStudentSnippet, friendlySourceTitle } from "../../lib/format";
import type {
  ScholarshipMatch,
  StudentResourceHit,
  StudentResourcesResponse,
} from "../../lib/api";
import { ScholarshipCard } from "../../components/domain/ScholarshipCard";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { Input, Select } from "../../components/ui/Input";
import { Tabs } from "../../components/ui/Tabs";

type RecTab = "scholarships" | "resources" | "support";

export function StudentScholarshipsScreen() {
  const { studentRequest } = useAuth();
  const toast = useToast();
  const [activeTab, setActiveTab] = useState<RecTab>("scholarships");

  // Scholarships state
  const [items, setItems] = useState<ScholarshipMatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  // Learning resources & support services state
  const [resData, setResData] = useState<StudentResourcesResponse | null>(null);
  const [resLoading, setResLoading] = useState(false);
  const [resError, setResError] = useState<string | null>(null);

  const loadScholarships = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await studentRequest<ScholarshipMatch[]>("/api/student/recommendations");
      setItems(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [studentRequest]);

  const loadResources = useCallback(async () => {
    setResLoading(true);
    setResError(null);
    try {
      const data = await studentRequest<StudentResourcesResponse>("/api/student/resources");
      setResData(data);
    } catch (err) {
      setResError((err as Error).message);
    } finally {
      setResLoading(false);
    }
  }, [studentRequest]);

  useEffect(() => {
    void loadScholarships();
    void loadResources();
  }, [loadScholarships, loadResources]);

  const setStatus = async (id: string, status: "saved" | "applied" | "dismissed") => {
    setBusyKey(`${id}:${status}`);
    try {
      await studentRequest(`/api/student/recommendations/${encodeURIComponent(id)}/status`, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setItems((prev) =>
        prev.map((item) => (item.scholarship_id === id ? { ...item, saved_status: status } : item)),
      );
      toast.success(`Scholarship marked as ${status}`);
    } catch (err) {
      toast.error("Could not update scholarship status", (err as Error).message);
    } finally {
      setBusyKey(null);
    }
  };

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter === "unactioned" && item.saved_status !== null) return false;
      if (statusFilter !== "all" && statusFilter !== "unactioned" && item.saved_status !== statusFilter)
        return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.provider.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q)
      );
    });
  }, [items, query, statusFilter]);

  const renderResourceList = (
    list: StudentResourceHit[],
    emptyTitle: string,
    emptyDesc: string,
    icon: React.ReactNode,
    category: string,
  ) => {
    if (resLoading) return <LoadingSkeleton rows={3} />;
    if (resError) return <ErrorState message={resError} onRetry={() => void loadResources()} />;
    if (list.length === 0) {
      return <EmptyState icon={icon} title={emptyTitle} description={emptyDesc} />;
    }
    return (
      <div className="grid gap-4 md:grid-cols-2">
        {list.map((hit) => (
          <Card key={hit.chunk_id} className="space-y-2.5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <FileText className="h-4 w-4 shrink-0 text-[#0F2A33]" aria-hidden="true" />
                <h3 className="truncate text-sm font-semibold text-[#0F172A]">
                  {friendlySourceTitle(hit.filename, category)}
                </h3>
              </div>
              {hit.page !== null && hit.page > 0 && (
                <Badge tone="neutral">Page {hit.page}</Badge>
              )}
            </div>
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-[#334155]">
              {cleanStudentSnippet(hit.snippet) || hit.snippet}
            </p>
          </Card>
        ))}
      </div>
    );
  };

  return (
    <div>
      <PageHeader
        title="Scholarships & Resources"
        subtitle="Verified scholarships matched to your eligibility profile, plus institutional learning resources and support services."
      />

      <div className="mb-5">
        <Tabs
          value={activeTab}
          onChange={setActiveTab}
          label="Recommendation categories"
          tabs={[
            {
              value: "scholarships",
              label: "Scholarships",
              count: items.length,
              icon: <Award className="h-4 w-4" aria-hidden="true" />,
            },
            {
              value: "resources",
              label: "Learning Resources",
              count: resData?.resources.length ?? 0,
              icon: <BookOpen className="h-4 w-4" aria-hidden="true" />,
            },
            {
              value: "support",
              label: "Support Services",
              count: resData?.support.length ?? 0,
              icon: <HeartHandshake className="h-4 w-4" aria-hidden="true" />,
            },
          ]}
        />
      </div>

      {activeTab === "scholarships" && (
        <>
          <div className="mb-5 grid gap-3 sm:grid-cols-3">
            <div className="sm:col-span-2 relative">
              <Input
                label="Search scholarships"
                placeholder="Search by name, provider, or keyword…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="pl-9"
              />
              <Search
                className="pointer-events-none absolute left-3 top-[38px] h-4 w-4 text-[#94A3B8]"
                aria-hidden="true"
              />
            </div>
            <Select
              label="Status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">All</option>
              <option value="saved">Saved</option>
              <option value="applied">Applied</option>
              <option value="unactioned">Not saved yet</option>
              <option value="dismissed">Dismissed</option>
            </Select>
          </div>

          {loading && <LoadingSkeleton rows={3} />}
          {error && <ErrorState message={error} onRetry={() => void loadScholarships()} />}

          {!loading && !error && filtered.length === 0 && (
            <EmptyState
              icon={<Award className="h-5 w-5" aria-hidden="true" />}
              title="No matching scholarships found"
              description={
                items.length === 0
                  ? "Staff have not published any verified scholarships matching your profile yet."
                  : "Try clearing your search or status filter."
              }
            />
          )}

          {!loading && !error && filtered.length > 0 && (
            <div className="grid gap-4 md:grid-cols-2">
              {filtered.map((item) => (
                <ScholarshipCard
                  key={item.scholarship_id}
                  scholarship={item}
                  busyStatus={
                    busyKey?.startsWith(`${item.scholarship_id}:`)
                      ? busyKey.split(":")[1]
                      : null
                  }
                  onSetStatus={(id, st) => void setStatus(id, st)}
                />
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === "resources" &&
        renderResourceList(
          resData?.resources ?? [],
          "No learning resources indexed yet",
          "When administrators publish PDFs under the 'resource' category, matched study guides and learning materials appear here.",
          <BookOpen className="h-5 w-5" aria-hidden="true" />,
          "resource",
        )}

      {activeTab === "support" &&
        renderResourceList(
          resData?.support ?? [],
          "No support service guides indexed yet",
          "When administrators publish PDFs under the 'support' category (counseling, grievance cell, hostel help), they appear here.",
          <HeartHandshake className="h-5 w-5" aria-hidden="true" />,
          "support",
        )}
    </div>
  );
}
