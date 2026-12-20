const KEYS = {
  staffSession: "sa_staff_session_v1",
  studentSession: "sa_student_session_v1",
  chatSessionId: "sa_chat_session_id_v1",
  trackedJobIds: "sa_tracked_job_ids_v1",
  uiLang: "sa_ui_lang_v1",
  savedChats: "sa_saved_chats_v1",
} as const;

export interface SavedChatSummary {
  id: string;
  title: string;
  updatedAt: string;
  messages: Array<{
    id: string;
    question: string;
    language: string;
    category: string;
    response?: unknown;
    error?: string;
    feedback?: "up" | "down";
    ticketCode?: string;
  }>;
}

export function safeGet<T>(key: string): T | null {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function safeSet(key: string, value: unknown): void {
  try {
    if (value === null || value === undefined) {
      window.localStorage.removeItem(key);
    } else {
      window.localStorage.setItem(key, JSON.stringify(value));
    }
  } catch {
    // Ignore storage quota or private-mode failures.
  }
}

export function getOrCreateChatSessionId(): string {
  const existing = safeGet<string>(KEYS.chatSessionId);
  if (existing) return existing;
  const generated =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID().replace(/-/g, "").slice(0, 16)
      : Math.random().toString(36).slice(2, 18);
  safeSet(KEYS.chatSessionId, generated);
  return generated;
}

export function getTrackedJobIds(): string[] {
  return safeGet<string[]>(KEYS.trackedJobIds) ?? [];
}

export function addTrackedJobId(jobId: string): string[] {
  const next = [jobId, ...getTrackedJobIds().filter((id) => id !== jobId)].slice(0, 15);
  safeSet(KEYS.trackedJobIds, next);
  return next;
}

export function removeTrackedJobId(jobId: string): string[] {
  const next = getTrackedJobIds().filter((id) => id !== jobId);
  safeSet(KEYS.trackedJobIds, next);
  return next;
}

export function getSavedChats(): SavedChatSummary[] {
  return safeGet<SavedChatSummary[]>(KEYS.savedChats) ?? [];
}

export function upsertSavedChat(chat: SavedChatSummary): SavedChatSummary[] {
  const existing = getSavedChats().filter((c) => c.id !== chat.id);
  const next = [chat, ...existing].slice(0, 20);
  safeSet(KEYS.savedChats, next);
  return next;
}

export function deleteSavedChat(id: string): SavedChatSummary[] {
  const next = getSavedChats().filter((c) => c.id !== id);
  safeSet(KEYS.savedChats, next);
  return next;
}

export { KEYS };
