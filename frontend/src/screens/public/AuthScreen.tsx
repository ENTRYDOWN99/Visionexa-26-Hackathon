import { useState, type FormEvent } from "react";
import { ArrowLeft, Check, Copy, Eye, EyeOff, GraduationCap, KeyRound, Moon, Sun } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { useToast } from "../../context/ToastContext";
import { LANGUAGES } from "../../lib/format";
import { Button } from "../../components/ui/Button";
import { Input, Select } from "../../components/ui/Input";

type AuthMode = "student_login" | "student_signup" | "staff_login";

/**
 * Clean full-viewport authentication page (no competing sidebar or duplicate logos).
 */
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
  const { isDark, toggleTheme } = useTheme();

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

  const isStaffTab = mode === "staff_login";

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
      toast.success("Profile created", "Copy and save your one-time access code.");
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

  return (
    <div className="flex min-h-dvh flex-col bg-[#F5F7F8]">
      {/* Minimal top bar */}
      <header className="flex h-16 items-center justify-between px-4 sm:px-8">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-2 text-sm font-semibold text-[#0F2A33] cursor-pointer"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0F2A33] text-white">
            <GraduationCap className="h-4.5 w-4.5" aria-hidden="true" />
          </span>
          <span>Student Assist</span>
        </button>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            title={isDark ? "Switch to light mode" : "Switch to dark mode"}
            aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#475569] hover:bg-slate-100 cursor-pointer"
          >
            {isDark ? <Sun className="h-4 w-4 text-[#FBBF24]" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
          </button>
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-[#475569] hover:bg-slate-200/70 hover:text-[#0F172A] cursor-pointer"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Back to chat</span>
          </button>
        </div>
      </header>

      {/* Centered single clean card */}
      <main className="flex flex-1 items-center justify-center px-4 pb-12 pt-4">
        <div className="w-full max-w-[420px]">
          {issuedCode ? (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 sm:p-7 shadow-[0_4px_24px_-8px_rgba(15,42,51,0.08)] space-y-5">
              <div className="space-y-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#FED7AA] bg-[#FFF7ED] px-2.5 py-0.5 text-xs font-semibold text-[#C2410C]">
                  <KeyRound className="h-3 w-3" aria-hidden="true" />
                  Shown once
                </span>
                <h1 className="text-xl font-semibold tracking-tight text-[#0F2A33]">
                  Save your access code
                </h1>
                <p className="text-sm text-[#64748B] leading-relaxed">
                  Keep this code somewhere safe. We store only a SHA-256 hash, so it cannot be recovered if lost.
                </p>
              </div>
              <div className="flex items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-3">
                <code className="break-all font-mono text-sm font-semibold text-[#0F2A33]">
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
              <Button variant="primary" className="w-full" onClick={onStudentSuccess}>
                Continue to My Space
              </Button>
            </div>
          ) : (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 sm:p-7 shadow-[0_4px_24px_-8px_rgba(15,42,51,0.08)]">
              <div className="mb-6 text-center">
                <h1 className="text-xl font-semibold tracking-tight text-[#0F2A33]">
                  {mode === "student_signup"
                    ? "Create your My Space"
                    : isStaffTab
                      ? "Staff & Admin sign in"
                      : "Welcome back"}
                </h1>
                <p className="mt-1 text-sm text-[#64748B]">
                  {mode === "student_signup"
                    ? "No email required — get a one-time access code."
                    : isStaffTab
                      ? "Use your institutional account credentials."
                      : "Sign in to access saved scholarships, checklists & tickets."}
                </p>
              </div>

              {/* Clean 2-way Student / Staff switcher */}
              <div className="mb-6 grid grid-cols-2 rounded-xl bg-[#F1F5F9] p-1">
                <button
                  type="button"
                  onClick={() => {
                    setMode("student_login");
                    setError(null);
                  }}
                  className={`min-h-[36px] rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    !isStaffTab
                      ? "bg-white text-[#0F2A33] shadow-xs"
                      : "text-[#64748B] hover:text-[#0F2A33]"
                  }`}
                >
                  Student
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("staff_login");
                    setError(null);
                  }}
                  className={`min-h-[36px] rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    isStaffTab
                      ? "bg-white text-[#0F2A33] shadow-xs"
                      : "text-[#64748B] hover:text-[#0F2A33]"
                  }`}
                >
                  Staff / Admin
                </button>
              </div>

              {staffNotice && isStaffTab && (
                <div role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-[#92400E]">
                  {staffNotice}
                </div>
              )}
              {studentNotice && !isStaffTab && (
                <div role="alert" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-[#92400E]">
                  {studentNotice}
                </div>
              )}

              {mode === "student_login" && (
                <form onSubmit={handleStudentLogin} className="space-y-4">
                  <Input
                    label="Access code"
                    type="password"
                    required
                    value={accessCode}
                    onChange={(e) => setAccessCode(e.target.value)}
                    placeholder="Enter your saved access code"
                  />
                  {error && (
                    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
                      {error}
                    </p>
                  )}
                  <Button type="submit" variant="primary" className="w-full" loading={loading}>
                    Sign in
                  </Button>
                  <p className="pt-1 text-center text-xs text-[#64748B]">
                    Don&apos;t have a code?{" "}
                    <button
                      type="button"
                      onClick={() => {
                        setMode("student_signup");
                        setError(null);
                      }}
                      className="font-semibold text-[#0F766E] hover:underline cursor-pointer"
                    >
                      Create profile
                    </button>
                  </p>
                </form>
              )}

              {mode === "student_signup" && (
                <form onSubmit={handleStudentSignup} className="space-y-3.5">
                  <Select label="Preferred language" value={lang} onChange={(e) => setLang(e.target.value)}>
                    {LANGUAGES.filter((l) => l.value !== "hinglish").map((l) => (
                      <option key={l.value} value={l.value}>
                        {l.label}
                      </option>
                    ))}
                  </Select>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input label="Degree (optional)" placeholder="e.g. B.Sc." value={degree} onChange={(e) => setDegree(e.target.value)} />
                    <Input label="Category (optional)" placeholder="Scholarship match" value={category} onChange={(e) => setCategory(e.target.value)} />
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input label="State (optional)" placeholder="e.g. Maharashtra" value={stateName} onChange={(e) => setStateName(e.target.value)} />
                    <Input label="Income (optional)" type="number" min="0" placeholder="Annual" value={income} onChange={(e) => setIncome(e.target.value)} />
                  </div>
                  {error && (
                    <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
                      {error}
                    </p>
                  )}
                  <Button type="submit" variant="primary" className="w-full" loading={loading}>
                    Create profile & get code
                  </Button>
                  <p className="pt-1 text-center text-xs text-[#64748B]">
                    Already have a code?{" "}
                    <button
                      type="button"
                      onClick={() => {
                        setMode("student_login");
                        setError(null);
                      }}
                      className="font-semibold text-[#0F766E] hover:underline cursor-pointer"
                    >
                      Sign in
                    </button>
                  </p>
                </form>
              )}

              {mode === "staff_login" && (
                <form onSubmit={handleStaffLogin} className="space-y-4">
                  <Input
                    label="Email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@college.edu"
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
                    Sign in
                  </Button>
                </form>
              )}
            </div>
          )}

          <p className="mt-5 text-center text-xs text-[#94A3B8]">
            You can always use Help Chat anonymously without signing in.
          </p>
        </div>
      </main>
    </div>
  );
}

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
