import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Award, Plus, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { AdminScholarship } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, EmptyState, ErrorState, LoadingSkeleton } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { Dialog } from "../../components/ui/Dialog";
import { Input, Select, Textarea } from "../../components/ui/Input";

export function ScholarshipsManageScreen({ isAdmin }: { isAdmin: boolean }) {
  const { staffRequest } = useAuth();
  const toast = useToast();
  const [rows, setRows] = useState<AdminScholarship[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [verFilter, setVerFilter] = useState("all");
  const [verifyingId, setVerifyingId] = useState<string | null>(null);

  // Create modal (admin only)
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("");
  const [description, setDescription] = useState("");
  const [deadline, setDeadline] = useState("");
  const [applyUrl, setApplyUrl] = useState("");
  const [maxIncome, setMaxIncome] = useState("");
  const [minMarks, setMinMarks] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setRows(await staffRequest<AdminScholarship[]>("/api/admin/scholarships"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [staffRequest]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((s) => {
      if (verFilter === "verified" && !s.verified_by) return false;
      if (verFilter === "unverified" && s.verified_by) return false;
      if (!q) return true;
      return s.name.toLowerCase().includes(q) || s.provider.toLowerCase().includes(q);
    });
  }, [rows, search, verFilter]);

  const handleVerify = async (id: string) => {
    setVerifyingId(id);
    try {
      const res = await staffRequest<{ scholarship_id: string; verified_by: string }>(
        `/api/admin/scholarships/${encodeURIComponent(id)}/verify`,
        { method: "POST" },
      );
      setRows((prev) =>
        prev.map((s) =>
          s.scholarship_id === id ? { ...s, verified_by: res.verified_by } : s,
        ),
      );
      toast.success("Scholarship verified", "It is now eligible for student recommendations.");
    } catch (err) {
      toast.error("Verification failed", (err as Error).message);
    } finally {
      setVerifyingId(null);
    }
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      await staffRequest("/api/admin/scholarships", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          provider: provider.trim(),
          description: description.trim(),
          deadline: deadline.trim() || null,
          apply_url: applyUrl.trim(),
          max_family_income: maxIncome.trim() ? Number(maxIncome) : null,
          min_marks_pct: minMarks.trim() ? Number(minMarks) : null,
        }),
      });
      toast.success("Scholarship created", "Verify it to publish to student recommendations.");
      setShowCreate(false);
      setName("");
      setProvider("");
      setDescription("");
      setDeadline("");
      setApplyUrl("");
      setMaxIncome("");
      setMinMarks("");
      await load();
    } catch (err) {
      toast.error("Could not create scholarship", (err as Error).message);
    } finally {
      setCreating(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Scholarship Management"
        subtitle="Only verified scholarships with non-expired deadlines appear in student recommendations."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              loading={loading}
              iconLeft={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Refresh
            </Button>
            {isAdmin && (
              <Button
                variant="primary"
                size="sm"
                onClick={() => setShowCreate(true)}
                iconLeft={<Plus className="h-4 w-4" aria-hidden="true" />}
              >
                Add scholarship
              </Button>
            )}
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <div className="sm:col-span-2 relative">
          <Input
            label="Search"
            placeholder="Scholarship name or provider…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
          <Search
            className="pointer-events-none absolute left-3 top-[38px] h-4 w-4 text-[#94A3B8]"
            aria-hidden="true"
          />
        </div>
        <Select label="Verification status" value={verFilter} onChange={(e) => setVerFilter(e.target.value)}>
          <option value="all">All records</option>
          <option value="verified">Verified</option>
          <option value="unverified">Pending verification</option>
        </Select>
      </div>

      {loading && rows.length === 0 && <LoadingSkeleton rows={3} />}
      {error && <ErrorState message={error} onRetry={() => void load()} />}

      {!loading && !error && (
        <DataTable
          rows={filtered}
          rowKey={(s) => s.scholarship_id}
          caption="Scholarships directory"
          empty={
            <EmptyState
              icon={<Award className="h-5 w-5" aria-hidden="true" />}
              title="No scholarships found"
              description={rows.length === 0 ? "Add a scholarship to get started." : "Try clearing your filters."}
            />
          }
          columns={[
            {
              key: "name",
              header: "Scholarship",
              render: (s) => (
                <div>
                  <p className="font-medium text-[#0F172A]">{s.name}</p>
                  <p className="text-xs text-[#64748B]">{s.provider || "—"}</p>
                </div>
              ),
            },
            {
              key: "deadline",
              header: "Deadline",
              render: (s) => <span className="tabular-nums text-xs">{formatDate(s.deadline)}</span>,
            },
            {
              key: "status",
              header: "Verification",
              render: (s) =>
                s.verified_by ? (
                  <Badge tone="success">
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Verified</span>
                  </Badge>
                ) : (
                  <Badge tone="warning">Pending verification</Badge>
                ),
            },
            {
              key: "actions",
              header: "Action",
              render: (s) =>
                !s.verified_by ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={verifyingId === s.scholarship_id}
                    onClick={() => void handleVerify(s.scholarship_id)}
                  >
                    Verify
                  </Button>
                ) : (
                  <span className="text-xs text-[#64748B]">By {s.verified_by}</span>
                ),
            },
          ]}
          renderMobileCard={(s) => (
            <Card className="space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-semibold text-sm text-[#0F172A]">{s.name}</p>
                  <p className="text-xs text-[#64748B]">{s.provider || "—"}</p>
                </div>
                {s.verified_by ? (
                  <Badge tone="success">Verified</Badge>
                ) : (
                  <Badge tone="warning">Pending</Badge>
                )}
              </div>
              <p className="text-xs text-[#475569]">Deadline: {formatDate(s.deadline)}</p>
              {!s.verified_by && (
                <Button
                  size="sm"
                  variant="secondary"
                  className="w-full"
                  loading={verifyingId === s.scholarship_id}
                  onClick={() => void handleVerify(s.scholarship_id)}
                >
                  Verify scholarship
                </Button>
              )}
            </Card>
          )}
        />
      )}

      <Dialog
        open={showCreate}
        onClose={() => !creating && setShowCreate(false)}
        title="Add Scholarship"
        description="New scholarships remain hidden from students until verified by staff or admin."
        footer={
          <>
            <Button variant="outline" onClick={() => setShowCreate(false)} disabled={creating}>
              Cancel
            </Button>
            <Button variant="primary" loading={creating} type="submit" form="create-sch-form">
              Create scholarship
            </Button>
          </>
        }
      >
        <form id="create-sch-form" onSubmit={handleCreate} className="space-y-3.5">
          <Input label="Scholarship name" required value={name} onChange={(e) => setName(e.target.value)} />
          <Input label="Provider" value={provider} onChange={(e) => setProvider(e.target.value)} placeholder="e.g. Govt. of Maharashtra" />
          <Textarea label="Description" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Deadline" type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            <Input label="Official application URL" type="url" placeholder="https://…" value={applyUrl} onChange={(e) => setApplyUrl(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Max family income (optional)" type="number" min="0" value={maxIncome} onChange={(e) => setMaxIncome(e.target.value)} />
            <Input label="Min marks % (optional)" type="number" min="0" max="100" value={minMarks} onChange={(e) => setMinMarks(e.target.value)} />
          </div>
        </form>
      </Dialog>
    </div>
  );
}
