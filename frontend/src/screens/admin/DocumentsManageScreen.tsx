import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Eye,
  FileText,
  History,
  Info,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type {
  DocumentSummary,
  DocumentVersion,
  DraftSubmissionResponse,
  IngestJob,
  PreviewHit,
  PublishResponse,
} from "../../lib/api";
import {
  DOC_CATEGORIES,
  DOC_LANGUAGES,
  formatDateTime,
} from "../../lib/format";
import { addTrackedJobId, getTrackedJobIds, removeTrackedJobId } from "../../lib/storage";
import { CanaryResults } from "../../components/domain/CanaryResults";
import { IngestionJobCard } from "../../components/domain/IngestionJobCard";
import { UploadDropzone } from "../../components/domain/UploadDropzone";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge, StatusBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { ConfirmationDialog, Dialog } from "../../components/ui/Dialog";
import { Input, Select } from "../../components/ui/Input";

export function DocumentsManageScreen({ isAdmin }: { isAdmin: boolean }) {
  const { staffRequest } = useAuth();
  const toast = useToast();

  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("all");
  const [sortBy, setSortBy] = useState<"updated" | "name" | "chunks">("updated");

  // Upload draft form (admin only)
  const [file, setFile] = useState<File | null>(null);
  const [category, setCategory] = useState("general");
  const [language, setLanguage] = useState("en");
  const [targetDocId, setTargetDocId] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Ingestion job polling (tracks submitted IDs in localStorage)
  const [jobIds, setJobIds] = useState<string[]>(() => getTrackedJobIds());
  const [jobs, setJobs] = useState<Record<string, IngestJob>>({});

  // Selected document version history drawer/panel
  const [selectedDoc, setSelectedDoc] = useState<DocumentSummary | null>(null);
  const [versions, setVersions] = useState<DocumentVersion[]>([]);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [versionsError, setVersionsError] = useState<string | null>(null);

  // Preview state per draft version
  const [previewQueries, setPreviewQueries] = useState<Record<number, string>>({});
  const [previewHits, setPreviewHits] = useState<Record<number, PreviewHit[]>>({});
  const [previewBusy, setPreviewBusy] = useState<number | null>(null);

  // Publish / Override state
  const [overrideCheck, setOverrideCheck] = useState<Record<number, boolean>>({});
  const [overrideReasons, setOverrideReasons] = useState<Record<number, string>>({});
  const [actionBusy, setActionBusy] = useState<string | null>(null);

  // Confirmation dialogs
  const [confirmState, setConfirmState] = useState<
    | { kind: "delete_doc"; doc: DocumentSummary }
    | { kind: "delete_version"; docId: string; version: number; status: string }
    | { kind: "restore_version"; docId: string; version: number }
    | { kind: "publish"; docId: string; version: number; blocked: boolean }
    | null
  >(null);

  const loadDocs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await staffRequest<DocumentSummary[]>("/api/admin/documents");
      setDocs(list);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest]);

  const loadVersions = useCallback(
    async (docId: string) => {
      if (!isAdmin) return;
      setVersionsLoading(true);
      setVersionsError(null);
      try {
        const list = await staffRequest<DocumentVersion[]>(
          `/api/admin/documents/${encodeURIComponent(docId)}/versions`,
        );
        setVersions(list);
      } catch (err) {
        setVersionsError((err as Error).message);
      } finally {
        setVersionsLoading(false);
      }
    },
    [staffRequest, isAdmin],
  );

  const fetchJob = useCallback(
    async (jobId: string) => {
      if (!isAdmin) return;
      try {
        const job = await staffRequest<IngestJob>(
          `/api/admin/documents/jobs/${encodeURIComponent(jobId)}`,
        );
        setJobs((prev) => ({ ...prev, [jobId]: job }));
        if (job.status === "ready") {
          void loadDocs();
          if (selectedDoc && selectedDoc.doc_id === job.doc_id) {
            void loadVersions(job.doc_id);
          }
        }
      } catch {
        // Ignore stale job IDs removed from DB
      }
    },
    [staffRequest, isAdmin, loadDocs, loadVersions, selectedDoc],
  );

  useEffect(() => {
    void loadDocs();
  }, [loadDocs]);

  // Initial fetch for tracked jobs
  useEffect(() => {
    if (!isAdmin || jobIds.length === 0) return;
    jobIds.forEach((id) => void fetchJob(id));
  }, [isAdmin, jobIds, fetchJob]);

  // Poll active jobs every 2.5s
  useEffect(() => {
    if (!isAdmin) return;
    const activeIds = jobIds.filter((id) => {
      const st = jobs[id]?.status;
      return !st || st === "queued" || st === "processing";
    });
    if (activeIds.length === 0) return;
    const timer = window.setInterval(() => {
      activeIds.forEach((id) => void fetchJob(id));
    }, 2500);
    return () => window.clearInterval(timer);
  }, [isAdmin, jobIds, jobs, fetchJob]);

  const filteredDocs = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = docs.filter((d) => {
      if (catFilter !== "all" && d.category !== catFilter) return false;
      if (!q) return true;
      return d.filename.toLowerCase().includes(q) || d.doc_id.toLowerCase().includes(q);
    });
    return [...list].sort((a, b) => {
      if (sortBy === "name") return a.filename.localeCompare(b.filename);
      if (sortBy === "chunks") return b.chunk_count - a.chunk_count;
      return b.updated_at.localeCompare(a.updated_at);
    });
  }, [docs, search, catFilter, sortBy]);

  const handleUploadDraft = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) {
      setUploadError("Select a PDF file before uploading.");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Only PDF files are supported.");
      return;
    }
    setUploadError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("category", category);
      fd.append("language", language);
      if (targetDocId) fd.append("doc_id", targetDocId);

      const sub = await staffRequest<DraftSubmissionResponse>("/api/admin/documents/draft", {
        method: "POST",
        body: fd,
      });

      if (sub.status === "unchanged") {
        toast.info("Identical to active version", sub.message);
      } else if (sub.status === "matches_archived") {
        toast.warning("Matches archived version", sub.message);
      } else {
        toast.success("Draft queued for indexing", sub.message);
        if (sub.job_id) {
          setJobIds(addTrackedJobId(sub.job_id));
          void fetchJob(sub.job_id);
        }
        setFile(null);
        await loadDocs();
      }
    } catch (err) {
      setUploadError((err as Error).message);
      toast.error("Draft upload failed", (err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const openVersions = (doc: DocumentSummary) => {
    setSelectedDoc(doc);
    setPreviewHits({});
    setVersions([]);
    void loadVersions(doc.doc_id);
  };

  const runPreview = async (docId: string, version: number) => {
    const q = (previewQueries[version] ?? "").trim();
    if (!q) return;
    setPreviewBusy(version);
    try {
      const hits = await staffRequest<PreviewHit[]>(
        `/api/admin/documents/${encodeURIComponent(docId)}/versions/${version}/preview`,
        {
          method: "POST",
          body: JSON.stringify({ question: q }),
        },
      );
      setPreviewHits((prev) => ({ ...prev, [version]: hits }));
    } catch (err) {
      toast.error("Preview failed", (err as Error).message);
    } finally {
      setPreviewBusy(null);
    }
  };

  const executeConfirm = async () => {
    if (!confirmState) return;
    setActionBusy(confirmState.kind);
    try {
      if (confirmState.kind === "delete_doc") {
        await staffRequest(`/api/admin/documents/${encodeURIComponent(confirmState.doc.doc_id)}`, {
          method: "DELETE",
        });
        toast.success("Document deleted", confirmState.doc.filename);
        if (selectedDoc?.doc_id === confirmState.doc.doc_id) setSelectedDoc(null);
        await loadDocs();
      } else if (confirmState.kind === "delete_version") {
        await staffRequest(
          `/api/admin/documents/${encodeURIComponent(confirmState.docId)}/versions/${confirmState.version}`,
          { method: "DELETE" },
        );
        toast.success(`Version v${confirmState.version} deleted`);
        await loadVersions(confirmState.docId);
        await loadDocs();
      } else if (confirmState.kind === "restore_version") {
        const res = await staffRequest<PublishResponse>(
          `/api/admin/documents/${encodeURIComponent(confirmState.docId)}/versions/${confirmState.version}/restore`,
          { method: "POST" },
        );
        toast.success(
          `Restored v${confirmState.version} as v${res.version}`,
          "Dependent records flagged for re-verification.",
        );
        await loadVersions(confirmState.docId);
        await loadDocs();
      } else if (confirmState.kind === "publish") {
        const override = Boolean(overrideCheck[confirmState.version]);
        const reason = (overrideReasons[confirmState.version] ?? "").trim();
        if (confirmState.blocked && (!override || reason.length < 5)) {
          toast.warning("Override reason required", "Confirm override and provide a clear reason (at least 5 characters).");
          setActionBusy(null);
          return;
        }
        const res = await staffRequest<PublishResponse>(
          `/api/admin/documents/${encodeURIComponent(confirmState.docId)}/versions/${confirmState.version}/publish`,
          {
            method: "POST",
            body: JSON.stringify({
              override_canary: override,
              override_reason: reason,
            }),
          },
        );
        const totalAffected =
          res.affected.scholarships.length +
          res.affected.faqs.length +
          res.affected.checklist_templates.length;
        toast.success(
          `Published v${res.version}`,
          totalAffected > 0
            ? `${totalAffected} dependent record(s) marked for re-verification.`
            : "Live student search updated atomically.",
        );
        await loadVersions(confirmState.docId);
        await loadDocs();
      }
      setConfirmState(null);
    } catch (err) {
      toast.error("Action failed", (err as Error).message);
    } finally {
      setActionBusy(null);
    }
  };

  const trackedJobs = jobIds.map((id) => jobs[id]).filter(Boolean) as IngestJob[];

  return (
    <div>
      <PageHeader
        title="Documents & Version Control"
        subtitle={
          isAdmin
            ? "Upload PDF drafts, monitor background ingestion, inspect canary quality gates, preview drafts, and publish or roll back atomically."
            : "View active institutional documents indexed for student Q&A. Upload, version control, and deletion require Administrator permissions."
        }
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadDocs()}
            loading={loading}
            iconLeft={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Refresh
          </Button>
        }
      />

      {!isAdmin && (
        <div className="mb-5 flex items-start gap-2 rounded-lg border border-[#99F6E4] bg-[#E6F6F4]/60 px-3.5 py-2.5 text-xs text-[#0F2A33]">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0F766E]" aria-hidden="true" />
          <span>Signed in as Staff (read-only library). Contact an Administrator to upload drafts, publish versions, or delete documents.</span>
        </div>
      )}

      {/* Admin Upload Draft */}
      {isAdmin && (
        <Card className="mb-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">Upload PDF Draft</h2>
              <p className="text-xs text-[#64748B]">
                New uploads never replace live student answers until you review the canary gate and click Publish.
              </p>
            </div>
            <Badge tone="info">Single-job safe queue</Badge>
          </div>

          <form onSubmit={handleUploadDraft} className="space-y-4">
            <UploadDropzone
              file={file}
              onFileChange={(f) => {
                setFile(f);
                setUploadError(null);
              }}
              disabled={uploading}
              error={uploadError}
            />

            <div className="grid gap-3 sm:grid-cols-3">
              <Select label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
                {DOC_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
              <Select label="Language" value={language} onChange={(e) => setLanguage(e.target.value)}>
                {DOC_LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </Select>
              <Select
                label="Target document"
                value={targetDocId}
                onChange={(e) => setTargetDocId(e.target.value)}
              >
                <option value="">(New document)</option>
                {docs.map((d) => (
                  <option key={d.doc_id} value={d.doc_id}>
                    {d.filename} (v{d.version})
                  </option>
                ))}
              </Select>
            </div>

            <div className="flex justify-end">
              <Button
                type="submit"
                variant="navy"
                loading={uploading}
                disabled={!file}
                iconLeft={<Upload className="h-4 w-4" aria-hidden="true" />}
              >
                Upload Draft
              </Button>
            </div>
          </form>
        </Card>
      )}

      {/* Admin Ingestion Jobs */}
      {isAdmin && trackedJobs.length > 0 && (
        <section className="mb-6 space-y-3" aria-label="Ingestion jobs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#0F172A]">
              Recent ingestion jobs ({trackedJobs.length})
            </h2>
            <span className="text-[11px] text-[#64748B]">
              Tracked via <code>GET /api/admin/documents/jobs/&#123;job_id&#125;</code>
            </span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {trackedJobs.map((job) => (
              <IngestionJobCard
                key={job.job_id}
                job={job}
                onRefresh={() => void fetchJob(job.job_id)}
                onDismiss={() => {
                  const next = removeTrackedJobId(job.job_id);
                  setJobIds(next);
                  setJobs((prev) => {
                    const copy = { ...prev };
                    delete copy[job.job_id];
                    return copy;
                  });
                }}
              />
            ))}
          </div>
        </section>
      )}

      {/* Filters */}
      <div className="mb-4 grid gap-3 sm:grid-cols-4">
        <div className="sm:col-span-2 relative">
          <Input
            label="Search documents"
            placeholder="Filename or document ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
          <Search
            className="pointer-events-none absolute left-3 top-[38px] h-4 w-4 text-[#94A3B8]"
            aria-hidden="true"
          />
        </div>
        <Select label="Category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
          <option value="all">All categories</option>
          {DOC_CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </Select>
        <Select label="Sort by" value={sortBy} onChange={(e) => setSortBy(e.target.value as "updated" | "name" | "chunks")}>
          <option value="updated">Recently updated</option>
          <option value="name">Filename (A–Z)</option>
          <option value="chunks">Chunk count</option>
        </Select>
      </div>

      {loading && docs.length === 0 && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void loadDocs()} />}

      {!loading && !error && (
        <DataTable
          rows={filteredDocs}
          rowKey={(d) => d.doc_id}
          caption="Institutional documents library"
          empty={
            <EmptyState
              icon={<FileText className="h-5 w-5" aria-hidden="true" />}
              title="No documents found"
              description={
                docs.length === 0
                  ? isAdmin
                    ? "Upload your first PDF draft above to begin indexing institutional content."
                    : "No documents have been uploaded yet."
                  : "Try clearing your search or category filter."
              }
            />
          }
          columns={[
            {
              key: "name",
              header: "Document",
              render: (d) => (
                <div className="min-w-0">
                  <p className="font-medium text-[#0F172A] break-words">{d.filename}</p>
                  <p className="font-mono text-[11px] text-[#64748B]">{d.doc_id}</p>
                </div>
              ),
            },
            {
              key: "category",
              header: "Category",
              render: (d) => <span className="capitalize text-[#334155]">{d.category}</span>,
            },
            {
              key: "version",
              header: "Version",
              render: (d) => <span className="tabular-nums font-medium">v{d.version}</span>,
            },
            {
              key: "chunks",
              header: "Chunks",
              render: (d) => <span className="tabular-nums">{d.chunk_count}</span>,
            },
            {
              key: "status",
              header: "Status",
              render: (d) => <StatusBadge status={d.status} />,
            },
            {
              key: "updated",
              header: "Updated",
              render: (d) => <span className="text-xs text-[#64748B] whitespace-nowrap">{formatDateTime(d.updated_at)}</span>,
            },
            ...(isAdmin
              ? [
                  {
                    key: "actions",
                    header: "Actions",
                    render: (d: DocumentSummary) => (
                      <div className="flex items-center gap-1.5">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => openVersions(d)}
                          iconLeft={<History className="h-3.5 w-3.5" aria-hidden="true" />}
                        >
                          Versions
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Delete ${d.filename}`}
                          onClick={() => setConfirmState({ kind: "delete_doc", doc: d })}
                        >
                          <Trash2 className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                        </Button>
                      </div>
                    ),
                  },
                ]
              : []),
          ]}
          renderMobileCard={(d) => (
            <Card className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-sm text-[#0F172A] break-words">{d.filename}</p>
                  <p className="font-mono text-[11px] text-[#64748B]">{d.doc_id}</p>
                </div>
                <StatusBadge status={d.status} />
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#475569] tabular-nums">
                <span className="capitalize">{d.category}</span>
                <span>v{d.version}</span>
                <span>{d.chunk_count} chunks</span>
                <span>{formatDateTime(d.updated_at)}</span>
              </div>
              {isAdmin && (
                <div className="flex gap-2 border-t border-[#E2E8F0] pt-3">
                  <Button
                    size="sm"
                    variant="secondary"
                    className="flex-1"
                    onClick={() => openVersions(d)}
                    iconLeft={<History className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Versions & Review
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setConfirmState({ kind: "delete_doc", doc: d })}
                    aria-label={`Delete ${d.filename}`}
                  >
                    <Trash2 className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                  </Button>
                </div>
              )}
            </Card>
          )}
        />
      )}

      {/* Version history & Draft Review modal */}
      <Dialog
        open={Boolean(selectedDoc)}
        onClose={() => setSelectedDoc(null)}
        title={selectedDoc ? `Version History — ${selectedDoc.filename}` : "Version History"}
        description="Inspect change summaries, canary test results, preview draft-only answers, publish, or roll back."
        maxWidth="max-w-4xl"
      >
        {versionsLoading && <LoadingSkeleton rows={2} />}
        {versionsError && (
          <ErrorState
            message={versionsError}
            onRetry={() => selectedDoc && void loadVersions(selectedDoc.doc_id)}
          />
        )}
        {!versionsLoading && !versionsError && versions.length === 0 && (
          <EmptyState
            title="No versions recorded"
            description="No version history records were returned for this document."
          />
        )}
        {!versionsLoading && !versionsError && versions.length > 0 && selectedDoc && (
          <div className="space-y-5">
            {versions.map((ver) => {
              const cs = ver.change_summary;
              const blocked = Boolean(ver.canary_results?.blocked);
              const isDraft = ver.status === "draft";
              const isArchived = ver.status === "archived";
              const isActive = ver.status === "active";

              return (
                <div
                  key={ver.version_id}
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-semibold text-[#0F172A]">Version v{ver.version}</h3>
                        <StatusBadge status={ver.status} />
                        <span className="text-xs text-[#64748B] capitalize">{ver.category}</span>
                      </div>
                      <p className="mt-1 text-xs text-[#64748B] tabular-nums">
                        Chunks: {ver.chunk_count} · Reused: {ver.reused_chunks} · Embedded: {ver.embedded_chunks} · Created {formatDateTime(ver.created_at)}
                        {ver.published_at ? ` · Published ${formatDateTime(ver.published_at)}` : ""}
                      </p>
                    </div>
                  </div>

                  {/* Change summary */}
                  {(isDraft || (cs && Object.keys(cs).length > 0)) && (
                    <div className="space-y-2 rounded-lg bg-[#F8FAFC] p-3 text-xs">
                      <h4 className="font-semibold text-[#0F172A]">Change summary</h4>
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                        <div>
                          <span className="text-[#64748B]">Added pages:</span>{" "}
                          <strong className="text-[#0F172A] tabular-nums">
                            {cs.pages_added?.length ? cs.pages_added.join(", ") : "None"}
                          </strong>
                        </div>
                        <div>
                          <span className="text-[#64748B]">Changed pages:</span>{" "}
                          <strong className="text-[#0F172A] tabular-nums">
                            {cs.pages_changed?.length ? cs.pages_changed.join(", ") : "None"}
                          </strong>
                        </div>
                        <div>
                          <span className="text-[#64748B]">Removed pages:</span>{" "}
                          <strong className="text-[#0F172A] tabular-nums">
                            {cs.pages_removed?.length ? cs.pages_removed.join(", ") : "None"}
                          </strong>
                        </div>
                        <div>
                          <span className="text-[#64748B]">Chunks Δ:</span>{" "}
                          <strong className="text-[#0F172A] tabular-nums">
                            {cs.chunks_before ?? 0} → {cs.chunks_after ?? ver.chunk_count}
                            {cs.chunk_delta_pct !== undefined ? ` (${cs.chunk_delta_pct > 0 ? "+" : ""}${cs.chunk_delta_pct}%)` : ""}
                          </strong>
                        </div>
                      </div>
                      {ver.scanned_pages.length > 0 && (
                        <p className="flex items-center gap-1.5 text-[#B45309]">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Scanned / sparse pages flagged: {ver.scanned_pages.join(", ")}</span>
                        </p>
                      )}
                      {ver.flagged_chunks.length > 0 && (
                        <p className="text-[#DC2626]">
                          Flagged chunks (instruction-like phrases): {ver.flagged_chunks.length}
                        </p>
                      )}
                      {cs.warnings && cs.warnings.length > 0 && (
                        <ul className="space-y-0.5 text-[#92400E]">
                          {cs.warnings.map((w, i) => (
                            <li key={i}>• {w}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {/* Canary gate */}
                  {(isDraft || ver.canary_results?.total) && (
                    <CanaryResults canary={ver.canary_results} />
                  )}

                  {/* Draft preview */}
                  {isDraft && (
                    <div className="space-y-3 rounded-lg border border-[#99F6E4] bg-[#E6F6F4]/35 p-3.5">
                      <div className="flex items-center gap-2 text-sm font-semibold text-[#0F2A33]">
                        <Eye className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
                        <span>Draft Preview (isolated to v{ver.version} only)</span>
                      </div>
                      <div className="flex flex-col gap-2 sm:flex-row">
                        <input
                          type="text"
                          value={previewQueries[ver.version] ?? ""}
                          onChange={(e) =>
                            setPreviewQueries((prev) => ({ ...prev, [ver.version]: e.target.value }))
                          }
                          placeholder="Ask a test question against this draft…"
                          className="min-h-[42px] flex-1 rounded-lg border border-[#CBD5E1] bg-white px-3 text-sm"
                        />
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={previewBusy === ver.version}
                          disabled={!(previewQueries[ver.version] ?? "").trim()}
                          onClick={() => void runPreview(selectedDoc.doc_id, ver.version)}
                        >
                          Preview draft
                        </Button>
                      </div>
                      {previewHits[ver.version] && (
                        <div className="space-y-2">
                          {previewHits[ver.version].length === 0 ? (
                            <p className="text-xs text-[#64748B]">No draft chunks matched this preview query.</p>
                          ) : (
                            previewHits[ver.version].map((h) => (
                              <div key={h.chunk_id} className="rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-xs">
                                <div className="mb-1 flex flex-wrap justify-between gap-2 text-[#475569]">
                                  <strong>{h.filename} — Page {h.page}</strong>
                                  <span className="tabular-nums">state={h.state} · dist {h.distance.toFixed(4)}</span>
                                </div>
                                <pre className="whitespace-pre-wrap break-words font-sans text-[#1E293B]">
                                  {h.snippet}
                                </pre>
                              </div>
                            ))
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Override controls when blocked */}
                  {isDraft && blocked && (
                    <div className="space-y-2 rounded-lg border border-red-200 bg-red-50/70 p-3.5 text-xs">
                      <label className="flex items-start gap-2 font-medium text-[#991B1B] cursor-pointer">
                        <input
                          type="checkbox"
                          className="mt-0.5 h-4 w-4 rounded border-red-300"
                          checked={Boolean(overrideCheck[ver.version])}
                          onChange={(e) =>
                            setOverrideCheck((prev) => ({ ...prev, [ver.version]: e.target.checked }))
                          }
                        />
                        <span>
                          Admin override: allow publishing despite blocked canary gate (this override and reason are permanently audit-logged).
                        </span>
                      </label>
                      {overrideCheck[ver.version] && (
                        <Input
                          label="Override reason (required)"
                          required
                          placeholder="Explain why publishing is safe despite canary failures…"
                          value={overrideReasons[ver.version] ?? ""}
                          onChange={(e) =>
                            setOverrideReasons((prev) => ({ ...prev, [ver.version]: e.target.value }))
                          }
                        />
                      )}
                    </div>
                  )}

                  {/* Version actions */}
                  <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#E2E8F0] pt-3">
                    {isActive && (
                      <span className="text-xs text-[#64748B]">
                        Active version cannot be deleted directly. Publish or restore another version first.
                      </span>
                    )}
                    {isDraft && (
                      <>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            setConfirmState({
                              kind: "delete_version",
                              docId: selectedDoc.doc_id,
                              version: ver.version,
                              status: ver.status,
                            })
                          }
                          iconLeft={<Trash2 className="h-3.5 w-3.5 text-[#DC2626]" aria-hidden="true" />}
                        >
                          Delete Draft
                        </Button>
                        <Button
                          size="sm"
                          variant="primary"
                          onClick={() =>
                            setConfirmState({
                              kind: "publish",
                              docId: selectedDoc.doc_id,
                              version: ver.version,
                              blocked,
                            })
                          }
                          iconLeft={<ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />}
                        >
                          Publish Draft
                        </Button>
                      </>
                    )}
                    {isArchived && (
                      <>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            setConfirmState({
                              kind: "delete_version",
                              docId: selectedDoc.doc_id,
                              version: ver.version,
                              status: ver.status,
                            })
                          }
                          iconLeft={<Trash2 className="h-3.5 w-3.5 text-[#DC2626]" aria-hidden="true" />}
                        >
                          Delete Archived
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            setConfirmState({
                              kind: "restore_version",
                              docId: selectedDoc.doc_id,
                              version: ver.version,
                            })
                          }
                          iconLeft={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
                        >
                          Restore v{ver.version}
                        </Button>
                      </>
                    )}
                    {ver.status === "failed" && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setConfirmState({
                            kind: "delete_version",
                            docId: selectedDoc.doc_id,
                            version: ver.version,
                            status: ver.status,
                          })
                        }
                        iconLeft={<Trash2 className="h-3.5 w-3.5 text-[#DC2626]" aria-hidden="true" />}
                      >
                        Delete Failed
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Dialog>

      {/* Confirmation dialog */}
      <ConfirmationDialog
        open={Boolean(confirmState)}
        onClose={() => !actionBusy && setConfirmState(null)}
        onConfirm={() => void executeConfirm()}
        loading={Boolean(actionBusy)}
        destructive={
          confirmState?.kind === "delete_doc" || confirmState?.kind === "delete_version"
        }
        title={
          confirmState?.kind === "delete_doc"
            ? "Delete entire document?"
            : confirmState?.kind === "delete_version"
              ? `Delete ${confirmState.status} version v${confirmState.version}?`
              : confirmState?.kind === "restore_version"
                ? `Restore archived version v${confirmState.version}?`
                : `Publish draft v${confirmState?.version ?? ""}?`
        }
        description={
          confirmState?.kind === "delete_doc"
            ? `This permanently deletes "${confirmState.doc.filename}", all versions, SQL chunk rows, and Chroma vectors.`
            : confirmState?.kind === "delete_version"
              ? `Version v${confirmState.version} and its stored file/vectors will be permanently removed.`
              : confirmState?.kind === "restore_version"
                ? "The stored PDF hash will be verified, matching vectors reused, and this version promoted atomically while archiving the current active version."
                : confirmState?.blocked
                  ? "Publishing with an overridden canary gate will be recorded in the audit log and will replace the currently active version atomically."
                  : "This atomically promotes the draft to live student search, archives the previous active version, and flags dependent FAQs/scholarships/checklists for re-verification."
        }
        confirmLabel={
          confirmState?.kind === "delete_doc"
            ? "Delete document"
            : confirmState?.kind === "delete_version"
              ? "Delete version"
              : confirmState?.kind === "restore_version"
                ? "Restore version"
                : "Publish now"
        }
      />
    </div>
  );
}
