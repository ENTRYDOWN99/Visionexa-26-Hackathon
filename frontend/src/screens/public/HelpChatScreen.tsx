import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  AlertTriangle,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  GraduationCap,
  HelpCircle,
  LifeBuoy,
  Phone,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  XCircle,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { apiRequest, type ChatResponse, type TicketView } from "../../lib/api";
import {
  CATEGORIES,
  EXAMPLE_QUESTIONS,
  UI_STRINGS,
  friendlyWarning,
} from "../../lib/format";
import { getOrCreateChatSessionId, type SavedChatSummary } from "../../lib/storage";
import { SourceCitationCard } from "../../components/domain/SourceCitationCard";
import { ConfidenceBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Dialog } from "../../components/ui/Dialog";
import { Input, Textarea } from "../../components/ui/Input";

interface ChatTurn {
  id: string;
  question: string;
  language: string;
  category: string;
  loading: boolean;
  response?: ChatResponse;
  error?: string;
  feedback?: "up" | "down";
  ticketCode?: string;
}

export function HelpChatScreen({
  language,
  initialCategory = "all",
  chatId,
  initialTurns,
  onSaveChat,
  onNavigateTrack,
}: {
  language: string;
  onLanguageChange?: (lang: string) => void;
  embedded?: boolean;
  initialCategory?: string;
  chatId?: string;
  initialTurns?: SavedChatSummary["messages"];
  onSaveChat?: (chat: SavedChatSummary) => void;
  onNavigateTrack?: (code: string) => void;
}) {
  const { student } = useAuth();
  const toast = useToast();
  const t = UI_STRINGS[language] ?? UI_STRINGS.en;

  const [category, setCategory] = useState(initialCategory);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>(() =>
    (initialTurns ?? []).map((m) => ({
      ...m,
      loading: false,
      response: m.response as ChatResponse | undefined,
    })),
  );
  const [sending, setSending] = useState(false);

  useEffect(() => {
    setCategory(initialCategory);
  }, [initialCategory]);

  // Persist completed conversation turns for ChatGPT-style Recent Chats.
  useEffect(() => {
    if (!onSaveChat || !chatId || turns.length === 0) return;
    if (turns.some((item) => item.loading)) return;
    const firstQ = turns[0]?.question ?? "Conversation";
    onSaveChat({
      id: chatId,
      title: firstQ.length > 42 ? `${firstQ.slice(0, 42)}…` : firstQ,
      updatedAt: new Date().toISOString(),
      messages: turns.map(({ loading: _l, ...rest }) => rest),
    });
  }, [turns, chatId, onSaveChat]);

  // Ticket modal state
  const [ticketTurn, setTicketTurn] = useState<ChatTurn | null>(null);
  const [ticketContact, setTicketContact] = useState("");
  const [ticketDetails, setTicketDetails] = useState("");
  const [ticketBusy, setTicketBusy] = useState(false);
  const [ticketError, setTicketError] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  useEffect(() => {
    if (turns.length > 0) {
      endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [turns.length]);

  const askQuestion = async (rawText?: string, opts?: { explainSimpler?: boolean }) => {
    const q = (rawText ?? question).trim();
    if (!q || sending) return;

    const turnId = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    if (!rawText) setQuestion("");
    setSending(true);
    setTurns((prev) => [
      ...prev,
      {
        id: turnId,
        question: opts?.explainSimpler ? `Explain simpler: ${q}` : q,
        language,
        category,
        loading: true,
      },
    ]);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const resp = await apiRequest<ChatResponse>("/api/chat", {
        method: "POST",
        signal: controller.signal,
        body: JSON.stringify({
          question: q,
          ui_language: language,
          category,
          session_id: getOrCreateChatSessionId(),
          explain_simpler: Boolean(opts?.explainSimpler),
        }),
      });
      setTurns((prev) =>
        prev.map((item) =>
          item.id === turnId ? { ...item, loading: false, response: resp } : item,
        ),
      );
    } catch (err) {
      if ((err as Error).name === "AbortError") return;
      setTurns((prev) =>
        prev.map((item) =>
          item.id === turnId
            ? { ...item, loading: false, error: (err as Error).message }
            : item,
        ),
      );
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void askQuestion();
    }
  };

  const submitFeedback = async (turn: ChatTurn, fb: "up" | "down") => {
    if (!turn.response?.log_id) return;
    try {
      await apiRequest<{ ok: boolean }>("/api/feedback", {
        method: "POST",
        body: JSON.stringify({ log_id: turn.response.log_id, feedback: fb }),
      });
      setTurns((prev) =>
        prev.map((item) => (item.id === turn.id ? { ...item, feedback: fb } : item)),
      );
      toast.success(fb === "up" ? "Feedback recorded — thank you!" : "Thanks — staff will review this.");
    } catch (err) {
      toast.error("Could not save feedback", (err as Error).message);
    }
  };

  const openTicketDialog = (turn: ChatTurn) => {
    setTicketTurn(turn);
    setTicketContact("");
    setTicketDetails(turn.question);
    setTicketError(null);
  };

  const submitTicket = async () => {
    if (!ticketTurn) return;
    const body = ticketDetails.trim();
    if (!body) {
      setTicketError("Please describe your question before submitting.");
      return;
    }
    setTicketBusy(true);
    setTicketError(null);
    try {
      const resp = ticketTurn.response;
      const created = await apiRequest<TicketView>("/api/tickets", {
        method: "POST",
        token: student?.accessToken,
        body: JSON.stringify({
          question: body,
          reason: resp?.escalation_reason ?? "user_request",
          language: ticketTurn.language,
          contact: ticketContact.trim(),
          ai_answer: resp?.answer ?? null,
          sources: (resp?.sources ?? []).map((s) => ({
            chunk_id: s.chunk_id,
            filename: s.filename,
            page: s.page,
          })),
        }),
      });
      setTurns((prev) =>
        prev.map((item) =>
          item.id === ticketTurn.id ? { ...item, ticketCode: created.public_code } : item,
        ),
      );
      setTicketTurn(null);
      toast.success("Support ticket created", `Tracking code: ${created.public_code}`);
    } catch (err) {
      setTicketError((err as Error).message);
    } finally {
      setTicketBusy(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-6rem)] w-full max-w-4xl flex-col">
      {/* Compact top intro & controls */}
      <div className={turns.length === 0 ? "pt-6 pb-6 sm:pt-10" : "pt-1 pb-4"}>
        {turns.length === 0 && (
          <div className="mb-7 text-center sm:text-left">
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-[#FED7AA] bg-[#FFF7ED] px-3 py-1 text-xs font-semibold text-[#C2410C]">
              <span className="h-2 w-2 rounded-full bg-[#EA580C]" aria-hidden="true" />
              <span>Verified Campus Assistant</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-[#0F2A33] sm:text-4xl">
              {t.heading}
            </h1>
            <p className="mx-auto mt-2.5 max-w-2xl text-sm leading-relaxed text-[#475569] sm:mx-0 sm:text-base">
              {t.subtitle}
            </p>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs font-medium text-[#64748B] sm:justify-start">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-[#0F766E]" aria-hidden="true" />
                Source-verified answers
              </span>
              <span className="inline-flex items-center gap-1.5">
                <BookOpen className="h-3.5 w-3.5 text-[#0F766E]" aria-hidden="true" />
                English, Hindi, Marathi & Hinglish
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-[#EA580C]" aria-hidden="true" />
                Human staff escalation anytime
              </span>
            </div>
          </div>
        )}

        {/* Filter bar — single clean row of topic pills (Language lives in top bar!) */}
        <div className="flex items-center justify-between gap-2">
          <div className="thin-scroll flex items-center gap-1.5 overflow-x-auto pb-1">
            {CATEGORIES.map((c) => {
              const active = category === c.value;
              return (
                <button
                  key={c.value}
                  type="button"
                  onClick={() => setCategory(c.value)}
                  aria-pressed={active}
                  className={`inline-flex min-h-[34px] shrink-0 items-center rounded-full border px-3 py-1 text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
                    active
                      ? "border-[#0F2A33] bg-[#0F2A33] text-white shadow-xs"
                      : "border-[#E2E8F0] bg-white text-[#475569] hover:border-[#99F6E4] hover:text-[#0F2A33]"
                  }`}
                >
                  {c.value === "all" ? "All topics" : c.label}
                </button>
              );
            })}
          </div>

          {turns.length > 0 && (
            <button
              type="button"
              onClick={() => setTurns([])}
              className="inline-flex min-h-[34px] shrink-0 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#475569] hover:bg-slate-50 hover:text-[#0F2A33] cursor-pointer whitespace-nowrap"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Clear</span>
            </button>
          )}
        </div>
      </div>

      {/* Conversation area */}
      <div className="flex-1 space-y-6 pb-4" aria-live="polite">
        {turns.length === 0 ? (
          <div className="space-y-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
              {t.examplesLabel}
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              {EXAMPLE_QUESTIONS.map((ex, idx) => {
                const Icon = [BookOpen, Sparkles, HelpCircle, GraduationCap][idx % 4];
                return (
                  <button
                    key={ex}
                    type="button"
                    onClick={() => void askQuestion(ex)}
                    className="group card-interactive flex min-h-[64px] items-center gap-3 rounded-2xl border border-[#E2E8F0] bg-white px-4 py-3.5 text-left cursor-pointer"
                  >
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#F1F5F9] text-[#0F2A33] transition-colors group-hover:bg-[#E6F6F4] group-hover:text-[#0F766E]">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </span>
                    <span className="min-w-0 flex-1 text-sm font-medium text-[#1E293B] leading-snug line-clamp-2">
                      {ex}
                    </span>
                    <ArrowUp className="h-4 w-4 shrink-0 rotate-45 text-[#94A3B8] transition-all group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#0F766E]" aria-hidden="true" />
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          turns.map((turn) => (
            <article key={turn.id} className="animate-message-in space-y-3">
              {/* Student bubble */}
              <div className="flex justify-end">
                <div className="max-w-[90%] rounded-2xl rounded-tr-sm bg-[#0F2A33] px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm sm:max-w-[75%]">
                  {turn.question}
                </div>
              </div>

              {/* Assistant loading / error / reply */}
              <div className="flex items-start gap-2.5 sm:gap-3">
                <span
                  className="mt-0.5 hidden h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#0F2A33] text-white shadow-xs sm:flex"
                  aria-hidden="true"
                >
                  <GraduationCap className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1">
                  {turn.loading && (
                    <div className="surface-elevated rounded-2xl border border-[#E2E8F0] bg-white p-4">
                      <div className="flex items-center gap-2.5 text-sm font-medium text-[#475569]">
                        <span className="inline-flex items-center gap-1" aria-hidden="true">
                          <span className="typing-dot h-2 w-2 rounded-full bg-[#0F766E]" />
                          <span className="typing-dot h-2 w-2 rounded-full bg-[#0F766E]" />
                          <span className="typing-dot h-2 w-2 rounded-full bg-[#0F766E]" />
                        </span>
                        <span>{t.checking}</span>
                      </div>
                    </div>
                  )}

                  {turn.error && (
                    <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-[#991B1B]">
                      <p className="font-semibold">Unable to process question</p>
                      <p className="mt-1 text-xs">{turn.error}</p>
                    </div>
                  )}

                  {turn.response && (
                    <AssistantAnswerCard
                      resp={turn.response}
                      strings={t}
                      feedback={turn.feedback}
                      ticketCode={turn.ticketCode}
                      onFeedback={(fb) => void submitFeedback(turn, fb)}
                      onExplainSimpler={() =>
                        void askQuestion(turn.question.replace(/^Explain simpler:\s*/i, ""), {
                          explainSimpler: true,
                        })
                      }
                      explainDisabled={sending}
                      onTalkToStaff={() => openTicketDialog(turn)}
                      onNavigateTrack={onNavigateTrack}
                    />
                  )}
                </div>
              </div>
            </article>
          ))
        )}
        <div ref={endRef} />
      </div>

      {/* Sticky accessible composer */}
      <div className="sticky bottom-0 z-10 -mx-1 pt-3 pb-2 safe-bottom bg-gradient-to-t from-[#F5F7F8] via-[#F5F7F8]/95 to-transparent">
        <div className="surface-elevated rounded-2xl border border-[#CBD5E1] bg-white p-2 transition-all focus-within:border-[#0F766E] focus-within:ring-4 focus-within:ring-[#0F766E]/10">
          <div className="flex items-end gap-2">
            <label htmlFor="chat-composer" className="sr-only">
              Ask your question
            </label>
            <textarea
              id="chat-composer"
              rows={2}
              value={question}
              maxLength={1000}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={t.placeholder}
              className="max-h-36 min-h-[48px] flex-1 resize-none bg-transparent px-2.5 py-1.5 text-sm text-[#0F172A] placeholder:text-[#94A3B8] focus:outline-none"
            />
            <Button
              type="button"
              onClick={() => void askQuestion()}
              loading={sending}
              disabled={!question.trim()}
              aria-label={t.send}
              iconRight={<ArrowUp className="h-4 w-4" aria-hidden="true" />}
              className="h-11 rounded-xl px-4"
            >
              <span className="hidden sm:inline">{t.send}</span>
            </Button>
          </div>
          <div className="mt-1 flex items-center justify-between px-2.5 text-[11px] text-[#64748B]">
            <span className="inline-flex items-center gap-1.5">
              <kbd className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-sans text-[10px] font-medium text-[#475569]">Enter</kbd>
              <span>to send</span>
              <span className="hidden sm:inline">· Shift+Enter for newline</span>
            </span>
            <span className="tabular-nums">{question.length}/1000</span>
          </div>
        </div>
        {turns.length === 0 && (
          <p className="mt-2 text-center text-[11px] text-[#64748B]">
            Answers are strictly grounded in approved college documents. Urgent issue? You can escalate to staff anytime.
          </p>
        )}
      </div>

      {/* Talk to Staff modal */}
      <Dialog
        open={Boolean(ticketTurn)}
        onClose={() => !ticketBusy && setTicketTurn(null)}
        title="Talk to College Staff"
        description="Submit this question for human review. You will receive a public tracking code immediately."
        footer={
          <>
            <Button variant="outline" onClick={() => setTicketTurn(null)} disabled={ticketBusy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => void submitTicket()} loading={ticketBusy}>
              Submit ticket
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {ticketTurn?.response?.escalation_reason === "sensitive" && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-[#991B1B]">
              <strong>Priority escalation:</strong> Sensitive tickets are automatically placed at the top of the staff review queue.
            </div>
          )}
          <Textarea
            label="Question / details"
            required
            rows={4}
            maxLength={2000}
            value={ticketDetails}
            onChange={(e) => setTicketDetails(e.target.value)}
            error={ticketError ?? undefined}
          />
          <Input
            label="Optional contact (email or phone)"
            hint="Only visible to authorized college staff handling your request."
            value={ticketContact}
            onChange={(e) => setTicketContact(e.target.value)}
            placeholder="you@college.edu or phone number"
          />
        </div>
      </Dialog>
    </div>
  );
}

function AssistantAnswerCard({
  resp,
  strings,
  feedback,
  ticketCode,
  onFeedback,
  onExplainSimpler,
  explainDisabled,
  onTalkToStaff,
  onNavigateTrack,
}: {
  resp: ChatResponse;
  strings: (typeof UI_STRINGS)["en"];
  feedback?: "up" | "down";
  ticketCode?: string;
  onFeedback: (fb: "up" | "down") => void;
  onExplainSimpler: () => void;
  explainDisabled: boolean;
  onTalkToStaff: () => void;
  onNavigateTrack?: (code: string) => void;
}) {
  const isSensitive = resp.escalation_reason === "sensitive";
  const isGreeting = resp.mode === "greeting";
  const isRefused = !resp.answerable && !isSensitive;
  const isLow = resp.answerable && !isGreeting && resp.confidence === "low";
  const displaySources = resp.sources.length > 0 ? resp.sources : resp.passages;

  if (isGreeting) {
    return (
      <div className="surface-elevated inline-block max-w-2xl rounded-2xl rounded-tl-sm border border-[#E2E8F0] bg-white px-4 py-3.5">
        <p className="text-sm leading-relaxed text-[#0F172A] sm:text-[15px]">
          {resp.answer}
        </p>
      </div>
    );
  }

  return (
    <div
      className={`surface-elevated rounded-2xl rounded-tl-sm border bg-white p-4 sm:p-5 space-y-4 ${
        isSensitive
          ? "border-red-300"
          : isRefused
            ? "border-amber-200"
            : isLow
              ? "border-amber-200"
              : "border-[#E2E8F0]"
      }`}
    >
      {/* Header status row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <ConfidenceBadge confidence={resp.confidence} isSensitive={isSensitive} />
        <div className="flex items-center gap-2 text-[11px] text-[#64748B]">
          {resp.mode === "generated" && (
            <span className="rounded bg-[#E6F6F4] px-1.5 py-0.5 font-medium text-[#0F766E]">
              Grounded summary
            </span>
          )}
          {resp.mode === "extractive" && resp.answerable && (
            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-[#475569]">
              Verified excerpt
            </span>
          )}
        </div>
      </div>

      {/* 1) Sensitive issue escalation */}
      {isSensitive && (
        <div role="alert" className="space-y-3 rounded-lg border border-red-200 bg-red-50 p-3.5 text-sm text-[#7F1D1D]">
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-[#DC2626]" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-semibold text-[#991B1B]">
                This matter requires immediate human support
              </p>
              <p className="leading-relaxed">
                {resp.answer ||
                  "This looks like a sensitive matter that should be handled directly by human staff."}
              </p>
            </div>
          </div>
          {resp.emergency_contact && (
            <div className="flex items-center gap-2 rounded-md border border-red-200 bg-white px-3 py-2 text-xs font-semibold text-[#991B1B]">
              <Phone className="h-4 w-4 shrink-0 text-[#DC2626]" aria-hidden="true" />
              <span>Emergency contact: {resp.emergency_contact}</span>
            </div>
          )}
        </div>
      )}

      {/* 2) Refused / No reliable source */}
      {isRefused && (
        <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-sm text-[#92400E]">
          <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-[#D97706]" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-semibold text-[#92400E]">No reliable institutional source found</p>
            <p className="leading-relaxed">
              {resp.answer ||
                "We could not find a matching passage in the verified documents. Please open a staff ticket for an official answer."}
            </p>
          </div>
        </div>
      )}

      {/* 3) Low-confidence warning */}
      {isLow && (
        <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-[#92400E] sm:text-sm">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" aria-hidden="true" />
          <span>{strings.lowConfidenceNotice}</span>
        </div>
      )}

      {/* Answer body (generated summary) */}
      {resp.answerable && resp.mode === "generated" && resp.answer && (
        <div className="space-y-2 rounded-xl border-l-[3px] border-[#0F766E] bg-[#F0FDFA] px-4 py-3">
          <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-[#0F172A] sm:text-[15px]">
            {resp.answer}
          </p>
          {resp.follow_up && (
            <p className="pt-1 text-xs text-[#475569]">
              <strong className="text-[#0F2A33]">Suggested follow-up:</strong> {resp.follow_up}
            </p>
          )}
        </div>
      )}

      {/* Warnings (friendly student-facing fallback notices) */}
      {resp.warnings.filter((w) => !w.toLowerCase().includes("not sure")).length > 0 && (
        <ul className="space-y-1 rounded-lg bg-[#F8FAFC] px-3 py-2 text-xs text-[#475569]">
          {resp.warnings
            .filter((w) => !w.toLowerCase().includes("not sure"))
            .map((w, idx) => (
              <li key={idx}>• {friendlyWarning(w)}</li>
            ))}
        </ul>
      )}

      {/* Verified citations */}
      {resp.answerable && displaySources.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
            Verified sources ({displaySources.length})
          </p>
          <div className="space-y-2">
            {displaySources.map((src, idx) => (
              <SourceCitationCard
                key={src.chunk_id}
                source={src}
                index={idx + 1}
                defaultExpanded={resp.mode !== "generated" && idx === 0}
              />
            ))}
          </div>
        </div>
      )}

      {/* Ticket created confirmation */}
      {ticketCode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-[#14532D]">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <CheckCircle2 className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
            Ticket created: <code className="rounded bg-white px-1.5 py-0.5 font-mono font-semibold">{ticketCode}</code>
          </span>
          {onNavigateTrack && (
            <button
              type="button"
              onClick={() => onNavigateTrack(ticketCode)}
              className="font-semibold text-[#15803D] underline cursor-pointer"
            >
              Track status
            </button>
          )}
        </div>
      )}

      {/* Actions bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-3">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onFeedback("up")}
            aria-pressed={feedback === "up"}
            className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors cursor-pointer ${
              feedback === "up"
                ? "border-emerald-300 bg-emerald-50 text-[#15803D]"
                : "border-[#E2E8F0] bg-white text-[#475569] hover:bg-slate-50"
            }`}
          >
            <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{strings.helpful}</span>
          </button>
          <button
            type="button"
            onClick={() => onFeedback("down")}
            aria-pressed={feedback === "down"}
            className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors cursor-pointer ${
              feedback === "down"
                ? "border-red-300 bg-red-50 text-[#DC2626]"
                : "border-[#E2E8F0] bg-white text-[#475569] hover:bg-slate-50"
            }`}
          >
            <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{strings.notHelpful}</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {resp.answerable && (
            <Button
              size="sm"
              variant="secondary"
              disabled={explainDisabled}
              onClick={onExplainSimpler}
              iconLeft={<Sparkles className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Explain simpler
            </Button>
          )}
          <Button
            size="sm"
            variant={isSensitive ? "danger" : isRefused || isLow ? "navy" : "outline"}
            onClick={onTalkToStaff}
            iconLeft={<LifeBuoy className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            {strings.talkToStaff}
          </Button>
        </div>
      </div>
    </div>
  );
}
