const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export interface ApiErrorShape {
  error?: { code: string; message: string };
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;
  if (!resp.ok) {
    const err = (data as ApiErrorShape)?.error;
    throw new ApiError(
      resp.status,
      err?.code ?? `http_${resp.status}`,
      err?.message ?? resp.statusText,
    );
  }
  return data as T;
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
}

export interface ChatResponse {
  answer: string | null;
  passages: SourceRef[];
  sources: SourceRef[];
  answerable: boolean;
  needs_human: boolean;
  escalation_reason: string | null;
  emergency_contact: string | null;
  sensitive_categories: string[];
  profile: string;
  mode: string;
  log_id: string;
  top_distance: number | null;
}

export interface TicketView {
  ticket_id: string;
  public_code: string;
  question: string;
  reason: string;
  status: string;
  assignee: string | null;
  created_at: string;
  age_days: number;
  is_aged: boolean;
  is_sensitive: boolean;
  events: { event_id: string; actor_role: string; event_type: string; body: string; created_at: string }[];
}
