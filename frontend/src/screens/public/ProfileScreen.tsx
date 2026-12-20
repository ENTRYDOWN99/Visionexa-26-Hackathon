import { ArrowRight, Globe, LogOut, Moon, Shield, Sun, User } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { LANGUAGES } from "../../lib/format";
import { PageHeader } from "../../components/layout/PageHeader";
import { RoleBadge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Select } from "../../components/ui/Input";

export function ProfileScreen({
  language,
  onLanguageChange,
  onNavigate,
}: {
  language: string;
  onLanguageChange: (lang: string) => void;
  onNavigate: (path: string) => void;
}) {
  const { staff, student, logoutStaff, logoutStudent } = useAuth();
  const { isDark, setTheme } = useTheme();

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="Profile & Account"
        subtitle="Manage your active session, language preference, and quick access to your workspace."
      />

      <div className="space-y-4">
        {/* Account identity */}
        {!staff && !student ? (
          <Card className="space-y-4">
            <div className="flex items-start gap-3">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#E6F6F4] text-[#0F766E]">
                <User className="h-5 w-5" aria-hidden="true" />
              </span>
              <div>
                <h2 className="text-base font-semibold text-[#0F2A33]">Browsing as Guest</h2>
                <p className="mt-1 text-sm text-[#64748B]">
                  You can ask questions and track tickets anonymously, or sign in to save scholarships, generate personalized checklists, and manage institutional content.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" onClick={() => onNavigate("/auth")}>
                Student Sign in / Sign up
              </Button>
              <Button
                variant="outline"
                onClick={() => onNavigate("/login/staff")}
                iconLeft={<Shield className="h-4 w-4" aria-hidden="true" />}
              >
                Staff & Admin Sign in
              </Button>
            </div>
          </Card>
        ) : (
          <Card className="space-y-4">
            {staff && (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#0F2A33] text-base font-bold uppercase text-white">
                    {staff.user.email.slice(0, 1)}
                  </span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="truncate text-base font-semibold text-[#0F2A33]">
                        {staff.user.email}
                      </h2>
                      <RoleBadge role={staff.user.role} />
                    </div>
                    <p className="text-xs text-[#64748B]">ID: {staff.user.user_id}</p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => onNavigate("/staff")}
                    iconRight={<ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Open Console
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      logoutStaff();
                      onNavigate("/");
                    }}
                    iconLeft={<LogOut className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Sign out
                  </Button>
                </div>
              </div>
            )}

            {student && (
              <div className={`flex flex-wrap items-center justify-between gap-3 ${staff ? "border-t border-[#E2E8F0] pt-4" : ""}`}>
                <div className="flex items-center gap-3 min-w-0">
                  <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#0F766E] text-base font-bold uppercase text-white">
                    S
                  </span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold text-[#0F2A33]">
                        My Space Profile
                      </h2>
                      <RoleBadge role="student" />
                    </div>
                    <p className="font-mono text-xs text-[#64748B]">
                      {student.studentId}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => onNavigate("/student")}
                    iconRight={<ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Open My Space
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      logoutStudent();
                      onNavigate("/");
                    }}
                    iconLeft={<LogOut className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Sign out
                  </Button>
                </div>
              </div>
            )}
          </Card>
        )}

        {/* Appearance */}
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            {isDark ? (
              <Moon className="h-4 w-4 text-[#14B8A6]" aria-hidden="true" />
            ) : (
              <Sun className="h-4 w-4 text-[#EA580C]" aria-hidden="true" />
            )}
            <h2 className="text-base font-semibold text-[#0F2A33]">Appearance</h2>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setTheme("light")}
              aria-pressed={!isDark}
              className={`flex min-h-[44px] items-center justify-center gap-2 rounded-xl border text-sm font-medium transition-colors cursor-pointer ${
                !isDark
                  ? "border-[#0F766E] bg-[#E6F6F4] text-[#0F2A33]"
                  : "border-[#E2E8F0] text-[#64748B] hover:bg-slate-100"
              }`}
            >
              <Sun className="h-4 w-4" aria-hidden="true" />
              <span>Light</span>
            </button>
            <button
              type="button"
              onClick={() => setTheme("dark")}
              aria-pressed={isDark}
              className={`flex min-h-[44px] items-center justify-center gap-2 rounded-xl border text-sm font-medium transition-colors cursor-pointer ${
                isDark
                  ? "border-[#14B8A6] bg-[#1B2B33] text-white"
                  : "border-[#E2E8F0] text-[#64748B] hover:bg-slate-100"
              }`}
            >
              <Moon className="h-4 w-4" aria-hidden="true" />
              <span>Dark</span>
            </button>
          </div>
        </Card>

        {/* Language preference */}
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
            <h2 className="text-base font-semibold text-[#0F2A33]">Language Preference</h2>
          </div>
          <Select
            label="Assistant reply & interface language"
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
            hint="Applies immediately to Help Chat and Explain Simpler responses."
          >
            {LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </Select>
        </Card>
      </div>
    </div>
  );
}
