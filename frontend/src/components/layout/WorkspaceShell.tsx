import { useEffect, useState, type ReactNode } from "react";
import {
  Award,
  BookOpen,
  CheckSquare,
  ClipboardList,
  FileText,
  Globe,
  GraduationCap,
  HelpCircle,
  LayoutDashboard,
  LifeBuoy,
  LogIn,
  LogOut,
  MessageSquare,
  MessageSquarePlus,
  PanelLeft,
  PanelLeftClose,
  Search,
  Shield,
  Trash2,
  User,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { LANGUAGES } from "../../lib/format";
import type { SavedChatSummary } from "../../lib/storage";

export interface WorkspaceShellProps {
  currentPath: string;
  onNavigate: (path: string) => void;
  language: string;
  onLanguageChange: (lang: string) => void;
  onNewChat: () => void;
  recentChats: SavedChatSummary[];
  activeChatId: string | null;
  onSelectChat: (chatId: string) => void;
  onDeleteChat: (chatId: string) => void;
  children: ReactNode;
}

export function WorkspaceShell({
  currentPath,
  onNavigate,
  language,
  onLanguageChange,
  onNewChat,
  recentChats,
  activeChatId,
  onSelectChat,
  onDeleteChat,
  children,
}: WorkspaceShellProps) {
  const { staff, student, logoutStaff, logoutStudent } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  const go = (path: string) => {
    setMobileOpen(false);
    onNavigate(path);
  };

  const isAdmin = staff?.user.role === "admin";
  const accountName = staff
    ? staff.user.email
    : student
      ? `Student ${student.studentId.slice(0, 6)}`
      : null;
  const accountRole = staff
    ? isAdmin
      ? "Administrator"
      : "Staff"
    : student
      ? "My Space"
      : null;

  const pageTitle = (() => {
    const map: Record<string, string> = {
      "/": "AI Student Assist",
      "/docs": "Available Documents",
      "/track": "Track Ticket",
      "/profile": "Profile & Account",
      "/auth": "Sign In & Sign Up",
      "/login/staff": "Staff Sign In",
      "/student": "My Space Overview",
      "/student/chat": "AI Help Assistant",
      "/student/scholarships": "Scholarships & Resources",
      "/student/checklists": "My Checklists",
      "/student/requests": "My Requests",
      "/staff": isAdmin ? "Operations Dashboard" : "Staff Dashboard",
      "/staff/tickets": "Ticket Management",
      "/staff/documents": isAdmin ? "Documents & Versions" : "Documents",
      "/staff/scholarships": "Scholarships",
      "/staff/faqs": "FAQs",
      "/staff/templates": "Checklist Templates",
    };
    return map[currentPath] ?? "AI Student Assist";
  })();

  const NavLink = ({
    path,
    label,
    icon,
    accentDot = false,
  }: {
    path: string;
    label: string;
    icon: ReactNode;
    accentDot?: boolean;
  }) => {
    const active = currentPath === path;
    return (
      <button
        type="button"
        onClick={() => go(path)}
        aria-current={active ? "page" : undefined}
        className={`group flex min-h-[38px] w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium transition-colors cursor-pointer ${
          active
            ? "bg-white/14 text-white"
            : "text-teal-50/75 hover:bg-white/8 hover:text-white"
        }`}
      >
        <span className={active ? "text-[#5EEAD4]" : "text-teal-200/70 group-hover:text-white"}>
          {icon}
        </span>
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {accentDot && (
          <span className="h-2 w-2 rounded-full bg-[#EA580C]" aria-hidden="true" />
        )}
      </button>
    );
  };

  const sidebarInner = (
    <div className="flex h-full flex-col bg-[#0F2A33] text-white">
      {/* Brand + close */}
      <div className="flex h-14 shrink-0 items-center justify-between gap-2 px-3.5">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            go("/");
          }}
          className="flex min-w-0 items-center gap-2.5 text-left cursor-pointer"
        >
          <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#0F766E] text-white shadow-sm">
            <GraduationCap className="h-4.5 w-4.5" aria-hidden="true" />
            <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-[#0F2A33] bg-[#EA580C]" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <span className="block truncate text-sm font-bold tracking-tight leading-tight">
              Student Assist
            </span>
            <span className="block truncate text-[10px] font-medium text-teal-200/70">
              Verified Campus AI
            </span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close sidebar"
          className="flex h-8 w-8 items-center justify-center rounded-lg text-teal-200 hover:bg-white/10 lg:hidden cursor-pointer"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={() => setSidebarOpen(false)}
          aria-label="Collapse sidebar"
          className="hidden h-8 w-8 items-center justify-center rounded-lg text-teal-200/80 hover:bg-white/10 hover:text-white lg:flex cursor-pointer"
        >
          <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {/* Primary CTA: + New chat (uses distinct Warm Coral-Amber accent!) */}
      <div className="px-3 pb-3">
        <button
          type="button"
          onClick={() => {
            setMobileOpen(false);
            onNewChat();
            go("/");
          }}
          className="flex min-h-[40px] w-full items-center justify-center gap-2 rounded-xl bg-[#EA580C] px-3 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[#C2410C] active:bg-[#9A3412] cursor-pointer"
        >
          <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
          <span>New chat</span>
        </button>
      </div>

      {/* Scrollable navigation */}
      <div className="dark-scroll flex-1 overflow-y-auto px-3 pb-3 space-y-5">
        {/* Explore */}
        <div className="space-y-1">
          <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-teal-200/50">
            Campus Help
          </p>
          <NavLink path="/" label="Help Chat" icon={<MessageSquare className="h-4 w-4" />} />
          <NavLink path="/docs" label="Available Docs" icon={<BookOpen className="h-4 w-4" />} />
          <NavLink path="/track" label="Track Ticket" icon={<Search className="h-4 w-4" />} />
        </div>

        {/* My Space */}
        {student && (
          <div className="space-y-1">
            <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-teal-200/50">
              My Space
            </p>
            <NavLink path="/student" label="Overview" icon={<LayoutDashboard className="h-4 w-4" />} />
            <NavLink path="/student/scholarships" label="Scholarships & Help" icon={<Award className="h-4 w-4" />} />
            <NavLink path="/student/checklists" label="My Checklists" icon={<CheckSquare className="h-4 w-4" />} />
            <NavLink path="/student/requests" label="My Requests" icon={<LifeBuoy className="h-4 w-4" />} />
          </div>
        )}

        {/* Staff / Admin console */}
        {staff && (
          <div className="space-y-1">
            <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-teal-200/50">
              {isAdmin ? "Admin Console" : "Staff Portal"}
            </p>
            <NavLink path="/staff" label="Dashboard" icon={<LayoutDashboard className="h-4 w-4" />} />
            <NavLink path="/staff/tickets" label="Tickets" icon={<LifeBuoy className="h-4 w-4" />} />
            <NavLink path="/staff/documents" label={isAdmin ? "Upload & Versions" : "Documents"} icon={<FileText className="h-4 w-4" />} accentDot={isAdmin} />
            <NavLink path="/staff/scholarships" label="Scholarships" icon={<Award className="h-4 w-4" />} />
            <NavLink path="/staff/faqs" label="FAQs" icon={<HelpCircle className="h-4 w-4" />} />
            <NavLink path="/staff/templates" label="Checklists" icon={<ClipboardList className="h-4 w-4" />} />
          </div>
        )}

        {/* Recent chats (ChatGPT-style!) */}
        {recentChats.length > 0 && (
          <div className="space-y-1">
            <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-teal-200/50">
              Recent chats
            </p>
            <ul className="space-y-0.5">
              {recentChats.slice(0, 10).map((chat) => {
                const isActive = currentPath === "/" && activeChatId === chat.id;
                return (
                  <li key={chat.id} className="group flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => {
                        setMobileOpen(false);
                        onSelectChat(chat.id);
                        go("/");
                      }}
                      className={`min-w-0 flex-1 truncate rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer ${
                        isActive
                          ? "bg-white/14 text-white font-medium"
                          : "text-teal-50/70 hover:bg-white/8 hover:text-white"
                      }`}
                    >
                      {chat.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteChat(chat.id)}
                      aria-label={`Delete chat ${chat.title}`}
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-teal-200/50 opacity-0 transition-opacity hover:bg-white/10 hover:text-red-300 group-hover:opacity-100 focus:opacity-100 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>

      {/* Bottom Profile / Auth footer */}
      <div className="shrink-0 border-t border-white/10 p-3 space-y-1.5 safe-bottom">
        {accountName ? (
          <>
            <button
              type="button"
              onClick={() => go("/profile")}
              className={`flex min-h-[46px] w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left transition-colors cursor-pointer ${
                currentPath === "/profile" ? "bg-white/14" : "hover:bg-white/8"
              }`}
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0F766E] text-xs font-bold uppercase text-white">
                {accountName.trim().slice(0, 1)}
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">{accountName}</p>
                <p className="truncate text-[10px] font-medium text-[#5EEAD4]">{accountRole}</p>
              </div>
              <User className="h-3.5 w-3.5 shrink-0 text-teal-200/70" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => {
                if (staff) logoutStaff();
                if (student) logoutStudent();
                go("/");
              }}
              className="flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-lg border border-white/15 px-3 py-1.5 text-xs font-medium text-teal-100/85 hover:bg-white/10 hover:text-white cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign out</span>
            </button>
          </>
        ) : (
          <div className="space-y-1.5">
            <button
              type="button"
              onClick={() => go("/auth")}
              className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-white/12 px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-white/20 cursor-pointer"
            >
              <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign in / Sign up</span>
            </button>
            <button
              type="button"
              onClick={() => go("/login/staff")}
              className="flex min-h-[34px] w-full items-center justify-center gap-1.5 rounded-lg px-2 py-1 text-[11px] font-medium text-teal-200/75 hover:bg-white/8 hover:text-white cursor-pointer"
            >
              <Shield className="h-3 w-3" aria-hidden="true" />
              <span>Staff & Admin Portal</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[#F5F7F8]">
      {/* Desktop persistent collapsible sidebar */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-200 lg:block ${
          sidebarOpen ? "w-64" : "w-0 overflow-hidden"
        }`}
      >
        <div className="h-dvh w-64">{sidebarInner}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-[#091D24]/60 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 h-dvh w-72 max-w-[84vw] shadow-2xl">
            {sidebarInner}
          </div>
        </div>
      )}

      {/* Main workspace */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Slim single-row top bar (ONE language dropdown!) */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-[#E2E8F0] bg-white/90 px-3 backdrop-blur-sm sm:px-5 safe-top">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[#0F2A33] hover:bg-slate-100 lg:hidden cursor-pointer"
            >
              <PanelLeft className="h-5 w-5" aria-hidden="true" />
            </button>
            {!sidebarOpen && (
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                aria-label="Expand sidebar"
                className="hidden h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#0F2A33] hover:bg-slate-100 lg:flex cursor-pointer"
              >
                <PanelLeft className="h-4.5 w-4.5" aria-hidden="true" />
              </button>
            )}
            <span className="truncate text-sm font-semibold text-[#0F2A33]">{pageTitle}</span>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2">
              <Globe className="h-3.5 w-3.5 text-[#0F766E] shrink-0" aria-hidden="true" />
              <label htmlFor="workspace-lang" className="sr-only">
                Select language
              </label>
              <select
                id="workspace-lang"
                value={language}
                onChange={(e) => onLanguageChange(e.target.value)}
                className="min-h-[34px] bg-transparent pr-1 text-xs font-medium text-[#0F172A] focus:outline-none cursor-pointer"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>

            {!accountName && (
              <button
                type="button"
                onClick={() => go("/auth")}
                className="hidden min-h-[36px] items-center gap-1.5 rounded-lg bg-[#0F2A33] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#134E4A] sm:inline-flex cursor-pointer whitespace-nowrap"
              >
                Sign in
              </button>
            )}
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="thin-scroll flex-1 overflow-y-auto px-3 py-4 sm:px-6 sm:py-5 safe-bottom">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
