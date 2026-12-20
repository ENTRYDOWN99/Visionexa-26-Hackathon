import { useState } from "react";
import { GraduationCap, Globe, Menu, Shield, UserCheck, X } from "lucide-react";
import { LANGUAGES } from "../../lib/format";
import { Button } from "../ui/Button";

export interface PublicHeaderProps {
  currentPath: string;
  onNavigate: (path: string) => void;
  language: string;
  onLanguageChange: (lang: string) => void;
  isStudentSignedIn: boolean;
  isStaffSignedIn: boolean;
  staffRole?: "staff" | "admin";
}

export function PublicHeader({
  currentPath,
  onNavigate,
  language,
  onLanguageChange,
  isStudentSignedIn,
  isStaffSignedIn,
  staffRole,
}: PublicHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const navItems = [
    { path: "/", label: "Help Chat" },
    { path: "/track", label: "Track Ticket" },
    { path: "/student", label: isStudentSignedIn ? "My Space" : "My Space" },
  ];

  const handleNav = (path: string) => {
    setMenuOpen(false);
    onNavigate(path);
  };

  return (
    <header className="sticky top-0 z-30 border-b border-[#E2E8F0]/90 bg-white/90 backdrop-blur-md shadow-[0_1px_3px_rgba(15,23,42,0.03)] safe-top">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-2 px-3 sm:px-6">
        {/* Brand */}
        <button
          type="button"
          onClick={() => handleNav("/")}
          className="group flex min-w-0 items-center gap-2.5 text-left cursor-pointer rounded-xl pr-2 py-1"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F2A33] text-white shadow-sm ring-1 ring-[#0F2A33]/10 transition-colors group-hover:bg-[#134E4A]">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-bold tracking-tight text-[#0F172A] leading-tight">
              AI Student Assist
            </span>
            <span className="hidden text-[11px] font-medium text-[#64748B] leading-tight sm:block">
              Verified Institutional Portal
            </span>
          </span>
        </button>

        {/* Desktop nav */}
        <nav aria-label="Primary navigation" className="hidden items-center gap-1 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-1 md:flex">
          {navItems.map((item) => {
            const active =
              item.path === "/" ? currentPath === "/" : currentPath.startsWith(item.path);
            return (
              <button
                key={item.path}
                type="button"
                onClick={() => handleNav(item.path)}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-sm font-medium transition-all cursor-pointer whitespace-nowrap ${
                  active
                    ? "bg-white text-[#0F2A33] shadow-xs ring-1 ring-[#E2E8F0]"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                {item.path === "/student" && isStudentSignedIn && (
                  <UserCheck className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                )}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right actions */}
        <div className="flex items-center gap-2">
          <div className="hidden items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2 sm:flex">
            <Globe className="h-4 w-4 text-[#64748B] shrink-0" aria-hidden="true" />
            <label htmlFor="header-lang" className="sr-only">
              Select language
            </label>
            <select
              id="header-lang"
              value={language}
              onChange={(e) => onLanguageChange(e.target.value)}
              className="min-h-[38px] bg-transparent pr-1 text-xs font-medium text-[#0F172A] focus:outline-none cursor-pointer"
            >
              {LANGUAGES.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </select>
          </div>

          <Button
            variant={isStaffSignedIn ? "navy" : "outline"}
            size="sm"
            onClick={() => handleNav(isStaffSignedIn ? "/staff" : "/login/staff")}
            iconLeft={<Shield className="h-3.5 w-3.5" aria-hidden="true" />}
            className="hidden md:inline-flex"
          >
            {isStaffSignedIn ? (staffRole === "admin" ? "Admin Console" : "Staff Console") : "Staff Login"}
          </Button>

          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={menuOpen}
            className="flex h-11 w-11 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-slate-50 md:hidden cursor-pointer"
          >
            {menuOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </div>
      </div>

      {/* Mobile menu */}
      {menuOpen && (
        <div className="border-t border-[#E2E8F0] bg-white px-3 pb-4 pt-2 shadow-md md:hidden">
          <nav aria-label="Mobile navigation" className="flex flex-col gap-1">
            {navItems.map((item) => {
              const active =
                item.path === "/" ? currentPath === "/" : currentPath.startsWith(item.path);
              return (
                <button
                  key={item.path}
                  type="button"
                  onClick={() => handleNav(item.path)}
                  className={`flex min-h-[44px] w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium cursor-pointer ${
                    active ? "bg-[#E6F6F4] text-[#0F2A33]" : "text-[#334155] hover:bg-slate-50"
                  }`}
                >
                  <span>{item.label}</span>
                  {item.path === "/student" && isStudentSignedIn && (
                    <span className="text-xs font-medium text-[#15803D]">Signed in</span>
                  )}
                </button>
              );
            })}
          </nav>

          <div className="mt-3 flex flex-col gap-2.5 border-t border-[#E2E8F0] pt-3">
            <label className="flex items-center justify-between gap-3 text-sm font-medium text-[#334155] px-1">
              <span className="flex items-center gap-1.5">
                <Globe className="h-4 w-4 text-[#64748B]" aria-hidden="true" />
                Language
              </span>
              <select
                value={language}
                onChange={(e) => onLanguageChange(e.target.value)}
                className="min-h-[40px] rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-sm"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </label>

            <Button
              variant={isStaffSignedIn ? "navy" : "outline"}
              className="w-full"
              onClick={() => handleNav(isStaffSignedIn ? "/staff" : "/login/staff")}
              iconLeft={<Shield className="h-4 w-4" aria-hidden="true" />}
            >
              {isStaffSignedIn ? (staffRole === "admin" ? "Admin Console" : "Staff Console") : "Staff Login"}
            </Button>
          </div>
        </div>
      )}
    </header>
  );
}
