import { useState } from "react";
import { apiRequest, type ChatResponse, type TicketView } from "./lib/api";

type Tab = "chat" | "track" | "myspace" | "admin";

const EXAMPLES = [
  "What is the passing percentage and internal-external split?",
  "पास होने के लिए न्यूनतम कितने प्रतिशत अंक चाहिए?",
  "O grade ke liye kitna SGPI chahiye?",
];

export default function App() {
  const [tab, setTab] = useState<Tab>("chat");

  // Chat state
  const [lang, setLang] = useState("en");
  const [category, setCategory] = useState("all");
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [chatRes, setChatRes] = useState<ChatResponse | null>(null);
  const [chatErr, setChatErr] = useState<string | null>(null);
  const [ticketContact, setTicketContact] = useState("");
  const [createdCode, setCreatedCode] = useState<string | null>(null);

  // Track state
  const [trackCode, setTrackCode] = useState("");
  const [trackedTicket, setTrackedTicket] = useState<TicketView | null>(null);
  const [trackErr, setTrackErr] = useState<string | null>(null);

  // Student My Space state
  const [stuToken, setStuToken] = useState<string | null>(null);
  const [stuCodeIn, setStuCodeIn] = useState("");
  const [newAccessCode, setNewAccessCode] = useState<string | null>(null);
  const [stuTickets, setStuTickets] = useState<TicketView[]>([]);
  const [stuErr, setStuErr] = useState<string | null>(null);

  // Admin / Staff state
  const [adminToken, setAdminToken] = useState<string | null>(null);
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPass, setAdminPass] = useState("");
  const [adminErr, setAdminErr] = useState<string | null>(null);
  const [staffTickets, setStaffTickets] = useState<TicketView[]>([]);
  const [dashboard, setDashboard] = useState<Record<string, unknown> | null>(null);

  async function submitQuestion() {
    setChatErr(null);
    setCreatedCode(null);
    setLoading(true);
    try {
      const res = await apiRequest<ChatResponse>("/api/chat", {
        method: "POST",
        body: JSON.stringify({ question, ui_language: lang, category }),
      });
      setChatRes(res);
    } catch (e) {
      setChatErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function createTicketFromChat() {
    if (!chatRes) return;
    const t = await apiRequest<TicketView>(
      "/api/tickets",
      {
        method: "POST",
        body: JSON.stringify({
          question,
          reason: chatRes.escalation_reason ?? "user_request",
          language: lang,
          contact: ticketContact,
          ai_answer: chatRes.answer,
          sources: chatRes.sources.map((s) => ({
            chunk_id: s.chunk_id,
            filename: s.filename,
            page: s.page,
          })),
        }),
      },
      stuToken,
    );
    setCreatedCode(t.public_code);
  }

  async function lookupTicket() {
    setTrackErr(null);
    setTrackedTicket(null);
    try {
      const t = await apiRequest<TicketView>(`/api/tickets/track/${encodeURIComponent(trackCode.trim())}`);
      setTrackedTicket(t);
    } catch (e) {
      setTrackErr((e as Error).message);
    }
  }

  async function createMySpace() {
    setStuErr(null);
    try {
      const res = await apiRequest<{ access_code: string; access_token: string }>("/api/student/profile", {
        method: "POST",
        body: JSON.stringify({ language: lang }),
      });
      setNewAccessCode(res.access_code);
      setStuToken(res.access_token);
      setStuTickets(await apiRequest<TicketView[]>("/api/student/tickets", {}, res.access_token));
    } catch (e) {
      setStuErr((e as Error).message);
    }
  }

  async function signInMySpace() {
    setStuErr(null);
    try {
      const res = await apiRequest<{ access_token: string }>("/api/student/access-login", {
        method: "POST",
        body: JSON.stringify({ access_code: stuCodeIn }),
      });
      setStuToken(res.access_token);
      setStuTickets(await apiRequest<TicketView[]>("/api/student/tickets", {}, res.access_token));
    } catch (e) {
      setStuErr((e as Error).message);
    }
  }

  async function signInAdmin() {
    setAdminErr(null);
    try {
      const res = await apiRequest<{ access_token: string }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: adminEmail, password: adminPass }),
      });
      setAdminToken(res.access_token);
      const [dash, tks] = await Promise.all([
        apiRequest<Record<string, unknown>>("/api/admin/dashboard", {}, res.access_token),
        apiRequest<TicketView[]>("/api/admin/tickets", {}, res.access_token),
      ]);
      setDashboard(dash);
      setStaffTickets(tks);
    } catch (e) {
      setAdminErr((e as Error).message);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b bg-white px-4 py-3 shadow-sm">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
          <h1 className="text-lg font-semibold text-slate-900">AI Student Assistance Platform</h1>
          <nav className="flex gap-1 text-sm">
            {(
              [
                ["chat", "Help Chat"],
                ["track", "Track Ticket"],
                ["myspace", "My Space"],
                ["admin", "Staff / Admin"],
              ] as [Tab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  tab === key
                    ? "bg-blue-600 text-white"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl p-4">
        {tab === "chat" && (
          <section className="mx-auto max-w-2xl space-y-4">
            <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">
              Profile <strong>lite</strong> (retrieval-only, no LLM). Answers show verified{" "}
              <strong>Original text</strong> passages with filename and page references.
              Generated &ldquo;Explain simpler&rdquo; and translated replies require{" "}
              <code>PROFILE=lite_plus</code>.
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="text-sm font-medium">
                Language
                <select
                  value={lang}
                  onChange={(e) => setLang(e.target.value)}
                  className="mt-1 w-full rounded-md border bg-white p-2 text-sm"
                >
                  <option value="en">English (en)</option>
                  <option value="hi">हिन्दी (hi)</option>
                  <option value="mr">मराठी (mr)</option>
                </select>
              </label>
              <label className="text-sm font-medium">
                Category
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="mt-1 w-full rounded-md border bg-white p-2 text-sm"
                >
                  <option value="all">All categories</option>
                  <option value="general">General</option>
                  <option value="scholarship">Scholarship</option>
                  <option value="procedure">Procedure</option>
                  <option value="support">Support</option>
                  <option value="resource">Resource</option>
                  <option value="faq">FAQ</option>
                </select>
              </label>
            </div>

            {!chatRes && (
              <div className="flex flex-wrap gap-2">
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    onClick={() => setQuestion(ex)}
                    className="rounded-full border bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-100"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            )}

            <textarea
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question in any language..."
              className="w-full rounded-md border bg-white p-3 text-sm"
            />
            <button
              onClick={submitQuestion}
              disabled={loading || !question.trim()}
              className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {loading ? "Checking verified sources..." : "Ask"}
            </button>

            {chatErr && (
              <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
                {chatErr}
              </div>
            )}

            {chatRes && (
              <div className="space-y-3 rounded-lg border bg-white p-4 shadow-sm">
                {chatRes.escalation_reason === "sensitive" ? (
                  <div className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-900">
                    {chatRes.answer}
                    {chatRes.emergency_contact && (
                      <p className="mt-1 font-semibold">Emergency contact: {chatRes.emergency_contact}</p>
                    )}
                  </div>
                ) : !chatRes.answerable ? (
                  <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                    {chatRes.answer}
                  </div>
                ) : (
                  <div className="space-y-3">
                    {chatRes.passages.map((p) => (
                      <div key={p.chunk_id} className="rounded-md border p-3">
                        <div className="mb-1 flex flex-wrap justify-between text-xs text-slate-600">
                          <span className="font-semibold text-slate-900">
                            {p.filename} — Page {p.page}
                          </span>
                          <span>
                            {p.label} · dist {p.distance.toFixed(4)}
                          </span>
                        </div>
                        <p className="whitespace-pre-wrap text-sm text-slate-800">{p.snippet}</p>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 border-t pt-3">
                  <input
                    value={ticketContact}
                    onChange={(e) => setTicketContact(e.target.value)}
                    placeholder="Optional email/phone for staff reply"
                    className="min-w-48 flex-1 rounded-md border px-2 py-1.5 text-sm"
                  />
                  <button
                    onClick={createTicketFromChat}
                    className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50"
                  >
                    Talk to staff
                  </button>
                </div>
                {createdCode && (
                  <p className="text-sm font-medium text-emerald-700">
                    Ticket created! Save your code: <code>{createdCode}</code>
                  </p>
                )}
              </div>
            )}
          </section>
        )}

        {tab === "track" && (
          <section className="mx-auto max-w-2xl space-y-4">
            <div className="flex gap-2">
              <input
                value={trackCode}
                onChange={(e) => setTrackCode(e.target.value)}
                placeholder="Enter ticket code (e.g. TKT-ABCD-EFGH)"
                className="flex-1 rounded-md border bg-white px-3 py-2 text-sm"
              />
              <button
                onClick={lookupTicket}
                className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white"
              >
                Track
              </button>
            </div>
            {trackErr && <p className="text-sm text-red-700">{trackErr}</p>}
            {trackedTicket && (
              <div className="space-y-2 rounded-lg border bg-white p-4 shadow-sm">
                <div className="flex justify-between">
                  <h2 className="font-semibold">{trackedTicket.public_code}</h2>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-xs">{trackedTicket.status}</span>
                </div>
                <p className="text-sm">{trackedTicket.question}</p>
                <ul className="space-y-1 border-t pt-2 text-xs text-slate-700">
                  {trackedTicket.events.map((ev) => (
                    <li key={ev.event_id}>
                      <strong>{ev.actor_role}</strong> ({ev.event_type}): {ev.body}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        {tab === "myspace" && (
          <section className="mx-auto max-w-2xl space-y-4">
            {!stuToken ? (
              <div className="space-y-3 rounded-lg border bg-white p-4 shadow-sm">
                <h2 className="font-semibold">Opt-in My Space</h2>
                <p className="text-xs text-slate-600">
                  Access codes are generated once and stored only as a SHA-256 hash.
                </p>
                <div className="flex gap-2">
                  <input
                    type="password"
                    value={stuCodeIn}
                    onChange={(e) => setStuCodeIn(e.target.value)}
                    placeholder="Access code"
                    className="flex-1 rounded-md border px-3 py-2 text-sm"
                  />
                  <button onClick={signInMySpace} className="rounded-md bg-blue-600 px-4 py-2 text-sm text-white">
                    Sign in
                  </button>
                </div>
                <button onClick={createMySpace} className="rounded-md border px-3 py-1.5 text-sm">
                  Create new opt-in profile
                </button>
                {stuErr && <p className="text-sm text-red-700">{stuErr}</p>}
              </div>
            ) : (
              <div className="space-y-3">
                {newAccessCode && (
                  <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">
                    Save this access code NOW (shown once): <code>{newAccessCode}</code>
                  </div>
                )}
                <h2 className="font-semibold">My requests ({stuTickets.length})</h2>
                {stuTickets.map((t) => (
                  <div key={t.ticket_id} className="rounded-lg border bg-white p-4 text-sm shadow-sm">
                    <div className="flex justify-between font-medium">
                      <span>{t.public_code}</span>
                      <span>{t.status}</span>
                    </div>
                    <p className="mt-1">{t.question}</p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {tab === "admin" && (
          <section className="space-y-4">
            {!adminToken ? (
              <div className="mx-auto max-w-md space-y-3 rounded-lg border bg-white p-4 shadow-sm">
                <h2 className="font-semibold">Staff / Admin Sign In</h2>
                <input
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  placeholder="Email"
                  className="w-full rounded-md border px-3 py-2 text-sm"
                />
                <input
                  type="password"
                  value={adminPass}
                  onChange={(e) => setAdminPass(e.target.value)}
                  placeholder="Password"
                  className="w-full rounded-md border px-3 py-2 text-sm"
                />
                <button onClick={signInAdmin} className="w-full rounded-md bg-slate-900 py-2 text-sm text-white">
                  Sign in
                </button>
                {adminErr && <p className="text-sm text-red-700">{adminErr}</p>}
              </div>
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-lg border bg-white p-4 shadow-sm">
                  <h2 className="mb-2 font-semibold">Aggregate Dashboard (no PII)</h2>
                  <pre className="max-h-96 overflow-auto rounded bg-slate-50 p-3 text-xs">
                    {JSON.stringify(dashboard, null, 2)}
                  </pre>
                </div>
                <div className="space-y-2 rounded-lg border bg-white p-4 shadow-sm">
                  <h2 className="font-semibold">Ticket Board (sensitive first)</h2>
                  {staffTickets.map((t) => (
                    <div key={t.ticket_id} className="rounded border p-2 text-xs">
                      <div className="flex justify-between font-semibold">
                        <span>
                          {t.is_sensitive ? "[SENSITIVE] " : ""}
                          {t.public_code}
                        </span>
                        <span>{t.status}</span>
                      </div>
                      <p className="mt-1 text-slate-700">{t.question}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
