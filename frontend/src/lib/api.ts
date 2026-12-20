const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export interface ApiErrorShape {
  error?: { code?: string; message?: string };
  detail?: string;
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export type Role = "student" | "staff" | "admin";

export interface HealthResponse {
  status: string;
  profile: string;
  embed_model: string;
  distance_space: string | null;
  vector_count: number;
}

export interface AuthUser {
  user_id: string;
  email: string;
  role: "staff" | "admin";
}

export interface LoginResponse {
  token_type: string;
  access_token: string;
  refresh_token: string;
  user: AuthUser;
}

export interface RefreshResponse {
  token_type: string;
  access_token: string;
}

export interface StudentProfileCreateResponse {
  student_id: string;
  access_code: string;
  token_type: string;
  access_token: string;
}

export interface StudentAccessLoginResponse {
  student_id: string;
  token_type: string;
  access_token: string;
}

export interface SourceRef {
  chunk_id: string;
  filename: string;
  page: number;
  snippet: string;
  distance: number;
  category: string;
  language: string;
  label: string;
  published_at: string | null;
}

export interface ChatResponse {
  answer: string | null;
  passages: SourceRef[];
  sources: SourceRef[];
  answerable: boolean;
  needs_human: boolean;
  escalation_reason: "low_confidence" | "sensitive" | "model_flag" | null;
  emergency_contact: string | null;
  sensitive_categories: string[];
  profile: string;
  mode: "extractive" | "generated" | "escalation" | "greeting";
  log_id: string;
  top_distance: number | null;
  fallback_used: boolean;
  injection_flagged: boolean;
  follow_up: string | null;
  confidence: "high" | "low" | "none";
  warnings: string[];
}

export interface TicketEvent {
  event_id: string;
  actor_role: string;
  event_type: string;
  body: string;
  created_at: string;
}

export interface TicketView {
  ticket_id: string;
  public_code: string;
  student_id: string | null;
  contact: string;
  language: string;
  question: string;
  question_en: string | null;
  ai_answer: string | null;
  sources: Array<{ chunk_id?: string; filename?: string; page?: number }>;
  reason: string;
  status: "open" | "in_review" | "resolved";
  assignee: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  age_days: number;
  is_aged: boolean;
  is_sensitive: boolean;
  events: TicketEvent[];
}

export interface ScholarshipMatch {
  scholarship_id: string;
  name: string;
  provider: string;
  description: string;
  deadline: string | null;
  closes_soon: boolean;
  apply_url: string;
  source_doc_id: string | null;
  source_filename: string | null;
  source_page: number | null;
  source_snippet: string | null;
  match_reasons: string[];
  saved_status: "saved" | "applied" | "dismissed" | null;
}

export interface ChecklistItemView {
  item_id: string;
  position: number;
  task: string;
  required_doc: string;
  source_chunk_id: string | null;
  done: boolean;
  done_at: string | null;
}

export interface ChecklistView {
  checklist_id: string;
  student_id: string | null;
  topic: string;
  title: string;
  sources: Array<Record<string, unknown>>;
  created_at: string;
  completed: number;
  total: number;
  progress_pct: number;
  items: ChecklistItemView[];
}

export interface StudentOverview {
  open_tickets: TicketView[];
  ticket_counts: { total: number; open: number; resolved: number };
  checklists: ChecklistView[];
  saved_scholarships: ScholarshipMatch[];
}

export interface StaffDashboardStats {
  ticket_counts: {
    total: number;
    open: number;
    in_review: number;
    resolved: number;
    sensitive_open: number;
    aged_open: number;
  };
  knowledge_gaps: Record<string, number>;
  answer_quality: {
    total_queries: number;
    unanswered_count: number;
    refusal_rate: number;
    thumbs_up: number;
    thumbs_down: number;
    avg_top_distance: number | null;
    p50_latency_ms: number | null;
    p95_latency_ms: number | null;
  };
  content_upkeep: {
    documents_total: number;
    unverified_scholarships: number;
    deadlines_next_30_days: Array<{ scholarship_id: string; name: string; deadline: string }>;
    flagged_chunks_count: number;
  };
  aggregate_usage: {
    queries_by_language: Record<string, number>;
    queries_by_profile: Record<string, number>;
    recommendation_actions: Record<string, number>;
    checklists_created: number;
    checklist_completion_rate: number;
  };
}

export interface DocumentSummary {
  doc_id: string;
  filename: string;
  category: string;
  version: number;
  status: "active" | "archived" | "draft" | "failed";
  chunk_count: number;
  updated_at: string;
}

export interface DraftSubmissionResponse {
  status: "queued" | "unchanged" | "matches_archived" | "ready";
  doc_id: string;
  version: number | null;
  job_id: string | null;
  message: string;
  archived_version: number | null;
}

export interface IngestJob {
  job_id: string;
  doc_id: string;
  version: number;
  status: "queued" | "processing" | "ready" | "failed";
  progress_pct: number;
  message: string;
  error: string | null;
  reused_chunks: number;
  embedded_chunks: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ChangeSummary {
  pages_added?: number[];
  pages_changed?: number[];
  pages_removed?: number[];
  chunks_before?: number;
  chunks_after?: number;
  chunk_delta_pct?: number;
  scanned_pages?: number[];
  flagged_chunks?: string[];
  missing_text_layer?: boolean;
  warnings?: string[];
}

export interface CanaryItem {
  id: string;
  language?: string;
  query?: string;
  expected_page?: number | null;
  retrieved_pages?: number[];
  top_distance?: number | null;
  passed: boolean;
  matched_by?: "page" | "facts" | null;
}

export interface CanaryResults {
  total?: number;
  passed?: number;
  failed?: number;
  blocked?: boolean;
  block_reason?: string | null;
  items?: CanaryItem[];
  avg_distance?: number | null;
  drift_warning?: string | null;
}

export interface DocumentVersion {
  version_id: string;
  doc_id: string;
  version: number;
  filename: string;
  category: string;
  status: "draft" | "active" | "archived" | "failed";
  chunk_count: number;
  reused_chunks: number;
  embedded_chunks: number;
  scanned_pages: number[];
  flagged_chunks: string[];
  change_summary: ChangeSummary;
  canary_results: CanaryResults;
  created_at: string;
  published_at: string | null;
  archived_at: string | null;
}

export interface PreviewHit {
  chunk_id: string;
  filename: string | null;
  page: number | null;
  version: number | null;
  state: string | null;
  distance: number;
  snippet: string;
}

export interface PublishResponse {
  status: string;
  doc_id: string;
  version: number;
  published_at: string;
  previous_version: number | null;
  affected: {
    scholarships: string[];
    faqs: string[];
    checklist_templates: string[];
  };
  retention_deleted_versions: number[];
  restored_from_version?: number;
}

export interface AdminScholarship {
  scholarship_id: string;
  name: string;
  provider: string;
  deadline: string | null;
  verified_by: string | null;
  is_active: boolean;
}

export interface AdminFaq {
  faq_id: string;
  language: string;
  question: string;
  answer_simple: string;
  verified_by: string | null;
  is_active: boolean;
}

export interface AdminChecklistTemplate {
  template_id: string;
  topic: string;
  title: string;
}

export interface StudentChecklistTemplate {
  template_id: string;
  topic: string;
  title: string;
  deadline_note: string;
  item_count: number;
}

export interface StudentResourceHit {
  chunk_id: string;
  filename: string | null;
  page: number | null;
  snippet: string;
  distance: number;
}

export interface PublicDocument {
  title: string;
  category: string;
  sections: number;
  updated_at: string | null;
}

export interface StudentResourcesResponse {
  resources: StudentResourceHit[];
  support: StudentResourceHit[];
}

interface RequestOptions extends RequestInit {
  token?: string | null;
  onUnauthorized?: () => Promise<string | null>;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { token, onUnauthorized, ...fetchOptions } = options;

  const exec = async (activeToken: string | null | undefined) => {
    const headers = new Headers(fetchOptions.headers);
    if (activeToken) {
      headers.set("Authorization", `Bearer ${activeToken}`);
    }
    if (
      !(fetchOptions.body instanceof FormData) &&
      fetchOptions.body &&
      !headers.has("Content-Type")
    ) {
      headers.set("Content-Type", "application/json");
    }
    const resp = await fetch(`${API_BASE}${path}`, { ...fetchOptions, headers });
    const text = await resp.text();
    let data: unknown = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }
    return { resp, data };
  };

  let { resp, data } = await exec(token);

  if (resp.status === 401 && onUnauthorized) {
    const newToken = await onUnauthorized();
    if (newToken) {
      ({ resp, data } = await exec(newToken));
    }
  }

  if (!resp.ok) {
    const shape = data as ApiErrorShape | null;
    const message = shape?.error?.message ?? shape?.detail ?? (resp.statusText || "Request failed");
    const code = shape?.error?.code ?? `http_${resp.status}`;
    throw new ApiError(resp.status, code, message);
  }
  return data as T;
}
