import { useState, type FormEvent } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  GraduationCap,
  KeyRound,
  Shield,
  UserPlus,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { LANGUAGES } from "../../lib/format";
import { Button } from "../../components/ui/Button";
import { Input, Select } from "../../components/ui/Input";

type AuthMode = "student_login" | "student_signup" | "staff_login";

function AuthShell({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="mx-auto my-2 grid max-w-4xl overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-[0_8px_30px_-10px_rgba(15,42,51,0.12)] md:grid-cols-12">
      {/* Left branded feature panel */}
      <div className="hidden flex-col justify-between bg-[#0F2A33] p-8 text-white md:col-span-5 md:flex">
        <div className="space-y-6">
          <div className="flex items-center gap-2.5">
            <span className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-[#0F766E] text-white">
              <GraduationCap className="h-5 w-5" aria-hidden="true" />
              <span className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full border-2 border-[#0F2A33] bg-[#EA580C]" />
            </span>
            <div>
              <p className="text-sm font-bold leading-tight">AI Student Assist</p>
              <p className="text-[11px] text-teal-200/75">Verified Campus Portal</p>
            </div>
          </div>

          <div className="space-y-2">
            <h2 className="text-xl font-bold leading-snug">
              Trusted answers, scholarships, and support — all in one place.
            </h2>
            <p className="text-sm leading-relaxed text-teal-100/80">
              Built for students, staff, and administrators with strict document verification and privacy by design.
            </p>
          </div>

          <ul className="space-y-3 text-xs text-teal-50/90">
            <li className="flex items-start gap-2.5">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#EA580C]" aria-hidden="true" />
              <span>Optional My Space with one-time hashed access codes — no forced registration.</span>
            </li>
            <li className="flex items-start gap-2.5">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
              <span>English, Hindi, Marathi & Hinglish answers grounded in approved college documents.</span>
            </li>
            <li className="flex items-start gap-2.5">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
              <span>Role-protected Staff & Admin workflows for tickets, FAQs, and draft publishing.</span>
            </li>
          </ul>
        </div>

        <p className="text-[11px] text-teal-200/60">
          Zero third-party trackers · Private by design
        </p>
      </div>

      {/* Right form panel */}
      <div className="p-5 sm:p-8 md:col-span-7">{children}</div>
    </div>
  );
}

export function UnifiedAuthScreen({
  initialMode = "student_login",
  defaultLanguage,
  onStudentSuccess,
  onStaffSuccess,
  onBack,
}: {
  initialMode?: AuthMode;
  defaultLanguage: string;
  onStudentSuccess: () => void;
  onStaffSuccess: () => void;
  onBack: () => void;
}) {
  const {
    loginStaff,
    staffNotice,
    createStudentProfile,
    loginStudentWithCode,
    studentNotice,
  } = useAuth();
  const toast = useToast();

  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Staff login state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd] = useState(false);

  // Student access login state
  const [accessCode, setAccessCode] = useState("");

  // Student sign-up state
  const [lang, setLang] = useState(defaultLanguage === "hinglish" ? "en" : defaultLanguage);
  const [degree, setDegree] = useState("");
  const [category, setCategory] = useState("");
  const [stateName, setStateName] = useState("");
  const [income, setIncome] = useState("");
  const [issuedCode, setIssuedCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const handleStaffLogin = async (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("Please enter both email and password.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      await loginStaff(email, password);
      onStaffSuccess();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleStudentLogin = async (e: FormEvent) => {
    e.preventDefault();
    if (!accessCode.trim()) {
      setError("Enter your saved access code.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      await loginStudentWithCode(accessCode);
      onStudentSuccess();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleStudentSignup = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await createStudentProfile({
        language: lang,
        degree_level: degree.trim(),
        category: category.trim(),
        state: stateName.trim(),
        income_bracket: income.trim() ? Number(income) : null,
      });
      setIssuedCode(res.access_code);
      toast.success("My Space profile created", "Copy and save your one-time access code.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const copyCode = async () => {
    if (!issuedCode) return;
    try {
      await navigator.clipboard.writeText(issuedCode);
      setCopied(true);
      toast.success("Access code copied");
    } catch {
      toast.warning("Copy manually", "Clipboard access was blocked.");
    }
  };

  if (issuedCode) {
    return (
      <AuthShell>
        <div className="space-y-4 py-4">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF7ED] border border-[#FED7AA] px-3 py-1 text-xs font-semibold text-[#C2410C]">
            <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
            Shown once only
          </span>
          <h1 className="text-xl font-bold text-[#0F2A33]">Save your My Space access code</h1>
          <p className="text-sm text-[#475569] leading-relaxed">
            Store this code safely. We only save its cryptographic SHA-256 hash, so it cannot be recovered later.
          </p>
          <div className="flex items-center justify-between gap-2 rounded-xl border border-[#FED7AA] bg-[#FFF7ED] px-3.5 py-3">
            <code className="break-all font-mono text-base font-bold text-[#0F2A33]">
              {issuedCode}
            </code>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void copyCode()}
              iconLeft={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            >
              {copied ? "Copied" : "Copy"}
            </Button>
          </div>
          <Button variant="accent" className="w-full" onClick={onStudentSuccess}>
            I saved my code — Open My Space
          </Button>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      {/* Mode switcher */}
      <div className="mb-5 grid grid-cols-3 gap-1 rounded-xl border border-[#E2E8F0] bg-[#F5F7F8] p-1">
        {(
          [
            ["student_login", "Student Login", KeyRound],
            ["student_signup", "Sign Up", UserPlus],
            ["staff_login", "Staff / Admin", Shield],
          ] as const
        ).map(([key, label, Icon]) => {
          const active = mode === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => {
                setMode(key);
                setError(null);
              }}
              className={`flex min-h-[38px] items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                active
                  ? "bg-white text-[#0F2A33] shadow-xs ring-1 ring-[#E2E8F0]"
                  : "text-[#64748B] hover:text-[#0F2A33]"
              }`}
            >
              <Icon className={`h-3.5 w-3.5 shrink-0 ${active ? "text-[#0F766E]" : ""}`} aria-hidden="true" />
              <span className="truncate">{label}</span>
            </button>
          );
        })}
      </div>

      {(staffNotice && mode === "staff_login") && (
        <div role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-[#92400E]">
          {staffNotice}
        </div>
      )}
      {(studentNotice && mode !== "staff_login") && (
        <div role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-[#92400E]">
          {studentNotice}
        </div>
      )}

      {mode === "student_login" && (
        <form onSubmit={handleStudentLogin} className="space-y-4">
          <div>
            <h1 className="text-lg font-bold text-[#0F2A33]">Sign in to My Space</h1>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Enter your saved access code to view your scholarships, checklists, and requests.
            </p>
          </div>
          <Input
            label="Access code"
            type="password"
            required
            value={accessCode}
            onChange={(e) => setAccessCode(e.target.value)}
            placeholder="Paste your one-time access code"
          />
          {error && (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
              {error}
            </p>
          )}
          <Button type="submit" variant="primary" className="w-full" loading={loading}>
            Sign in
          </Button>
          <p className="text-center text-xs text-[#64748B]">
            New here?{" "}
            <button
              type="button"
              onClick={() => {
                setMode("student_signup");
                setError(null);
              }}
              className="font-semibold text-[#0F766E] hover:underline cursor-pointer"
            >
              Create free My Space profile
            </button>
          </p>
        </form>
      )}

      {mode === "student_signup" && (
        <form onSubmit={handleStudentSignup} className="space-y-3.5">
          <div>
            <h1 className="text-lg font-bold text-[#0F2A33]">Create opt-in profile</h1>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Optional details help match eligible scholarships. No email or password required.
            </p>
          </div>
          <Select label="Preferred language" value={lang} onChange={(e) => setLang(e.target.value)}>
            {LANGUAGES.filter((l) => l.value !== "hinglish").map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </Select>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Degree level (optional)" placeholder="e.g. UG, B.Sc." value={degree} onChange={(e) => setDegree(e.target.value)} />
            <Input label="Category (optional)" placeholder="For scholarship matching" value={category} onChange={(e) => setCategory(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="State (optional)" placeholder="e.g. Maharashtra" value={stateName} onChange={(e) => setStateName(e.target.value)} />
            <Input label="Annual income (optional)" type="number" min="0" placeholder="Optional cap match" value={income} onChange={(e) => setIncome(e.target.value)} />
          </div>
          {error && (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
              {error}
            </p>
          )}
          <Button type="submit" variant="accent" className="w-full" loading={loading}>
            Generate one-time access code
          </Button>
        </form>
      )}

      {mode === "staff_login" && (
        <form onSubmit={handleStaffLogin} className="space-y-4">
          <div>
            <h1 className="text-lg font-bold text-[#0F2A33]">Staff & Administrator Sign In</h1>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Use your institutional account to triage tickets, verify FAQs, and manage documents.
            </p>
          </div>
          <Input
            label="Institutional email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="staff@college.edu"
          />
          <div className="relative">
            <Input
              label="Password"
              type={showPwd ? "text" : "password"}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="pr-11"
            />
            <button
              type="button"
              onClick={() => setShowPwd((v) => !v)}
              aria-label={showPwd ? "Hide password" : "Show password"}
              className="absolute right-1.5 top-[32px] flex h-9 w-9 items-center justify-center rounded-md text-[#64748B] hover:bg-slate-100 cursor-pointer"
            >
              {showPwd ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
            </button>
          </div>
          {error && (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
              {error}
            </p>
          )}
          <Button type="submit" variant="navy" className="w-full" loading={loading}>
            Sign in to console
          </Button>
        </form>
      )}

      <button
        type="button"
        onClick={onBack}
        className="mt-4 w-full text-center text-xs font-medium text-[#64748B] hover:text-[#0F2A33] cursor-pointer"
      >
        ← Continue anonymously to Help Chat
      </button>
    </AuthShell>
  );
}

// Re-export wrappers for direct route usage
export function StaffLoginScreen({
  onSuccess,
  onBack,
}: {
  onSuccess: () => void;
  onBack: () => void;
}) {
  return (
    <UnifiedAuthScreen
      initialMode="staff_login"
      defaultLanguage="en"
      onStaffSuccess={onSuccess}
      onStudentSuccess={onBack}
      onBack={onBack}
    />
  );
}

export function StudentAuthScreen({
  defaultLanguage,
  onSuccess,
  onBack,
}: {
  defaultLanguage: string;
  onSuccess: () => void;
  onBack: () => void;
}) {
  return (
    <UnifiedAuthScreen
      initialMode="student_login"
      defaultLanguage={defaultLanguage}
      onStudentSuccess={onSuccess}
      onStaffSuccess={onBack}
      onBack={onBack}
    />
  );
}
