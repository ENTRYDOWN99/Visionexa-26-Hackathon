import { useEffect, useState, type ReactNode } from "react";
import {
  Award,
  BookOpen,
  CheckSquare,
  ChevronsLeft,
  ChevronsRight,
  ClipboardList,
  FileText,
  Globe,
  GraduationCap,
  HelpCircle,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  MessageSquare,
  MessageSquarePlus,
  Moon,
  PanelLeft,
  PanelLeftClose,
  Search,
  Sun,
  Trash2,
  User,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { LANGUAGES } from "../../lib/format";
import { safeGet, safeSet, type SavedChatSummary } from "../../lib/storage";

const COLLAPSE_KEY = "sa_sidebar_collapsed_v1";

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
  const { isDark, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState<boolean>(() => safeGet<boolean>(COLLAPSE_KEY) ?? false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      safeSet(COLLAPSE_KEY, next);
      return next;
    });
  };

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
      "/": "Help Chat",
      "/docs": "Available Documents",
      "/track": "Track Ticket",
      "/profile": "Profile",
      "/student": "Overview",
      "/student/chat": "Help Chat",
      "/student/scholarships": "Scholarships & Resources",
      "/student/checklists": "My Checklists",
      "/student/requests": "My Requests",
      "/staff": isAdmin ? "Admin Dashboard" : "Staff Dashboard",
      "/staff/tickets": "Tickets",
      "/staff/documents": isAdmin ? "Documents & Versions" : "Documents (Read-only)",
      "/staff/scholarships": isAdmin ? "Scholarships" : "Verify Scholarships",
      "/staff/faqs": "FAQs",
      "/staff/templates": "Checklist Templates",
    };
    return map[currentPath] ?? "AI Student Assist";
  })();

  const NavLink = ({
    path,
    label,
    icon,
    tag,
    isMini,
  }: {
    path: string;
    label: string;
    icon: ReactNode;
    tag?: string;
    isMini: boolean;
  }) => {
    const active = currentPath === path;
    return (
      <button
        type="button"
        onClick={() => go(path)}
        title={isMini ? label : undefined}
        aria-label={isMini ? label : undefined}
        aria-current={active ? "page" : undefined}
        className={`relative group flex min-h-[40px] w-full items-center rounded-xl transition-all cursor-pointer ${
          isMini ? "justify-center px-0" : "gap-2.5 px-3 py-2 text-left"
        } text-[13px] font-medium ${
          active
            ? isDark
              ? "bg-[#1B2B33] text-white"
              : "bg-[#E6F6F4] text-[#0F2A33]"
            : isDark
              ? "text-[#9BB2BC] hover:bg-[#17252C] hover:text-white"
              : "text-[#475569] hover:bg-slate-200/60 hover:text-[#0F172A]"
        }`}
      >
        {/* Left-edge vertical active indicator bar (matches reference screenshots!) */}
        {active && (
          <span
            className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-[#14B8A6]"
            aria-hidden="true"
          />
        )}
        <span
          className={`shrink-0 ${
            active
              ? "text-[#14B8A6]"
              : isDark
                ? "text-[#7A94A0] group-hover:text-white"
                : "text-[#64748B] group-hover:text-[#0F2A33]"
          }`}
        >
          {icon}
        </span>
        {!isMini && (
          <>
            <span className="min-w-0 flex-1 truncate">{label}</span>
            {tag && (
              <span className="rounded bg-[#FFF7ED] border border-[#FED7AA] px-1.5 py-0.5 text-[10px] font-semibold text-[#C2410C]">
                {tag}
              </span>
            )}
          </>
        )}
        {isMini && tag && (
          <span
            className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-[#EA580C]"
            aria-hidden="true"
          />
        )}
      </button>
    );
  };

  const renderSidebar = (isMini: boolean, isMobileDrawer = false) => (
    <div
      className={`flex h-full flex-col border-r transition-colors ${
        isDark
          ? "border-[#1F2F37] bg-[#0F181D] text-[#E6EEF1]"
          : "border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]"
      }`}
    >
      {/* Brand header */}
      <div
        className={`flex h-14 shrink-0 items-center gap-2 ${
          isMini ? "justify-center px-2" : "justify-between px-3.5"
        }`}
      >
        <button
          type="button"
          onClick={() => {
            onNewChat();
            go("/");
          }}
          title="AI Student Assist"
          className={`flex min-w-0 items-center gap-2.5 text-left cursor-pointer ${
            isMini ? "justify-center" : ""
          }`}
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F766E] text-white shadow-sm">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          {!isMini && (
            <span className="min-w-0">
              <span className="block truncate text-sm font-bold tracking-tight leading-tight">
                Student Assist
              </span>
              <span
                className={`block truncate text-[10px] font-semibold uppercase tracking-wider ${
                  isDark ? "text-[#6F8B96]" : "text-[#64748B]"
                }`}
              >
                Verified Campus AI
              </span>
            </span>
          )}
        </button>

        {isMobileDrawer && (
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close sidebar"
            className={`flex h-8 w-8 items-center justify-center rounded-lg cursor-pointer ${
              isDark ? "text-[#9BB2BC] hover:bg-[#1B2B33]" : "text-[#64748B] hover:bg-slate-200/70"
            }`}
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* New Chat action */}
      <div className={isMini ? "px-2 pb-2" : "px-3 pb-3"}>
        <button
          type="button"
          title="New chat"
          aria-label="New chat"
          onClick={() => {
            setMobileOpen(false);
            onNewChat();
            go("/");
          }}
          className={`flex min-h-[38px] w-full items-center justify-center gap-2 rounded-xl border text-[13px] font-medium transition-colors cursor-pointer ${
            isMini ? "px-0" : "px-3"
          } ${
            isDark
              ? "border-[#283B45] bg-[#142128] text-[#E6EEF1] hover:border-[#14B8A6] hover:bg-[#182931]"
              : "border-[#CBD5E1] bg-white text-[#0F2A33] hover:border-[#0F766E] hover:bg-[#F0FDFA]"
          }`}
        >
          <MessageSquarePlus className="h-4 w-4 shrink-0 text-[#14B8A6]" aria-hidden="true" />
          {!isMini && <span>New chat</span>}
        </button>
      </div>

      {/* Scrollable navigation groups */}
      <div className={`thin-scroll flex-1 overflow-y-auto pb-3 space-y-4 ${isMini ? "px-2" : "px-3"}`}>
        {/* Group 1: Assistant */}
        <div className="space-y-1">
          {!isMini ? (
            <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
              Workspace
            </p>
          ) : null}
          <NavLink isMini={isMini} path="/" label="Help Chat" icon={<MessageSquare className="h-[18px] w-[18px]" />} />
          <NavLink isMini={isMini} path="/docs" label="Available Docs" icon={<BookOpen className="h-[18px] w-[18px]" />} />
          <NavLink isMini={isMini} path="/track" label="Track Ticket" icon={<Search className="h-[18px] w-[18px]" />} />
        </div>

        {/* Group 2: Student My Space */}
        {student && (
          <div className="space-y-1">
            {isMini ? (
              <div className={`mx-2 border-t ${isDark ? "border-[#1F2F37]" : "border-[#E2E8F0]"}`} />
            ) : (
              <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
                My Space
              </p>
            )}
            <NavLink isMini={isMini} path="/student" label="Overview" icon={<LayoutDashboard className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/student/scholarships" label="Scholarships & Help" icon={<Award className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/student/checklists" label="My Checklists" icon={<CheckSquare className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/student/requests" label="My Requests" icon={<LifeBuoy className="h-[18px] w-[18px]" />} />
          </div>
        )}

        {/* Group 3: Staff / Admin */}
        {staff && !isAdmin && (
          <div className="space-y-1">
            {isMini ? (
              <div className={`mx-2 border-t ${isDark ? "border-[#1F2F37]" : "border-[#E2E8F0]"}`} />
            ) : (
              <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
                Support Desk
              </p>
            )}
            <NavLink isMini={isMini} path="/staff" label="Overview" icon={<LayoutDashboard className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/staff/tickets" label="Tickets" icon={<LifeBuoy className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/staff/faqs" label="FAQs" icon={<HelpCircle className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/staff/scholarships" label="Verify Scholarships" icon={<Award className="h-[18px] w-[18px]" />} />
            <NavLink isMini={isMini} path="/staff/documents" label="View Documents" icon={<FileText className="h-[18px] w-[18px]" />} />
          </div>
        )}

        {staff && isAdmin && (
          <>
            <div className="space-y-1">
              {isMini ? (
                <div className={`mx-2 border-t ${isDark ? "border-[#1F2F37]" : "border-[#E2E8F0]"}`} />
              ) : (
                <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
                  Operations
                </p>
              )}
              <NavLink isMini={isMini} path="/staff" label="Dashboard" icon={<LayoutDashboard className="h-[18px] w-[18px]" />} />
              <NavLink isMini={isMini} path="/staff/tickets" label="Tickets" icon={<LifeBuoy className="h-[18px] w-[18px]" />} />
              <NavLink isMini={isMini} path="/staff/faqs" label="FAQs" icon={<HelpCircle className="h-[18px] w-[18px]" />} />
              <NavLink isMini={isMini} path="/staff/scholarships" label="Scholarships" icon={<Award className="h-[18px] w-[18px]" />} />
              <NavLink isMini={isMini} path="/staff/templates" label="Checklists" icon={<ClipboardList className="h-[18px] w-[18px]" />} />
            </div>
            <div className="space-y-1">
              {isMini ? (
                <div className={`mx-2 border-t ${isDark ? "border-[#1F2F37]" : "border-[#E2E8F0]"}`} />
              ) : (
                <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
                  Governance
                </p>
              )}
              <NavLink
                isMini={isMini}
                path="/staff/documents"
                label="Documents & Versions"
                icon={<FileText className="h-[18px] w-[18px]" />}
                tag="Admin"
              />
            </div>
          </>
        )}

        {/* Recent chats (shown when expanded) */}
        {!isMini && recentChats.length > 0 && (
          <div className="space-y-0.5">
            <p className={`px-3 pb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-[#647D88]" : "text-[#94A3B8]"}`}>
              Recent
            </p>
            <ul className="space-y-0.5">
              {recentChats.slice(0, 8).map((chat) => {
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
                      className={`min-w-0 flex-1 truncate rounded-lg px-3 py-1.5 text-left text-[12.5px] transition-colors cursor-pointer ${
                        isActive
                          ? isDark
                            ? "bg-[#1B2B33] text-white font-medium"
                            : "bg-slate-200/80 text-[#0F172A] font-medium"
                          : isDark
                            ? "text-[#9BB2BC] hover:bg-[#17252C] hover:text-white"
                            : "text-[#475569] hover:bg-slate-200/50 hover:text-[#0F172A]"
                      }`}
                    >
                      {chat.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteChat(chat.id)}
                      aria-label={`Delete chat ${chat.title}`}
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[#849CA6] opacity-0 transition-opacity hover:text-[#F87171] group-hover:opacity-100 focus:opacity-100 cursor-pointer"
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

      {/* Bottom Profile + « Collapse / » Expand footer (matches reference images 2 & 3!) */}
      <div
        className={`shrink-0 border-t p-2.5 space-y-2 safe-bottom ${
          isDark ? "border-[#1F2F37]" : "border-[#E2E8F0]"
        }`}
      >
        {accountName ? (
          <div className="space-y-1">
            <button
              type="button"
              onClick={() => go("/profile")}
              title={isMini ? `${accountName} (${accountRole})` : undefined}
              className={`flex min-h-[42px] w-full items-center rounded-xl transition-colors cursor-pointer ${
                isMini ? "justify-center px-0" : "gap-2.5 px-2.5 py-1.5 text-left"
              } ${
                currentPath === "/profile"
                  ? isDark
                    ? "bg-[#1B2B33]"
                    : "bg-[#E6F6F4]"
                  : isDark
                    ? "hover:bg-[#17252C]"
                    : "hover:bg-slate-200/60"
              }`}
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0F766E] text-xs font-bold uppercase text-white">
                {accountName.trim().slice(0, 1)}
              </span>
              {!isMini && (
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-semibold">{accountName}</p>
                  <p className="truncate text-[11px] text-[#14B8A6]">{accountRole}</p>
                </div>
              )}
            </button>
            {!isMini && (
              <button
                type="button"
                onClick={() => {
                  if (staff) logoutStaff();
                  if (student) logoutStudent();
                  go("/");
                }}
                className={`flex min-h-[34px] w-full items-center gap-2 rounded-lg px-2.5 text-xs font-medium transition-colors cursor-pointer ${
                  isDark
                    ? "text-[#9BB2BC] hover:bg-red-950/50 hover:text-[#F87171]"
                    : "text-[#64748B] hover:bg-red-50 hover:text-[#DC2626]"
                }`}
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sign out</span>
              </button>
            )}
          </div>
        ) : (
          <button
            type="button"
            title={isMini ? "Sign in" : undefined}
            aria-label={isMini ? "Sign in" : undefined}
            onClick={() => go("/auth")}
            className={`flex min-h-[40px] w-full items-center rounded-xl transition-colors cursor-pointer ${
              isMini ? "justify-center px-0" : "gap-2.5 px-2.5 py-2 text-left"
            } ${isDark ? "hover:bg-[#17252C]" : "hover:bg-slate-200/60"}`}
          >
            <span
              className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
                isDark ? "bg-[#1B2B33] text-[#9BB2BC]" : "bg-slate-200 text-[#475569]"
              }`}
            >
              <User className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            {!isMini && (
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold">Sign in</p>
                <p className={`text-[11px] ${isDark ? "text-[#7A94A0]" : "text-[#64748B]"}`}>
                  Student or Staff
                </p>
              </div>
            )}
          </button>
        )}

        {/* Prominent bottom Collapse / Expand button (desktop only, matches images 2 & 3!) */}
        {!isMobileDrawer && (
          <button
            type="button"
            onClick={toggleCollapsed}
            title={isMini ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={isMini ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!isMini}
            className={`flex min-h-[40px] w-full items-center justify-center rounded-xl border text-xs font-semibold transition-colors cursor-pointer focus:outline-none ${
              isMini ? "px-0" : "gap-2 px-3"
            } ${
              isDark
                ? "border-[#283B45] bg-[#142128] text-[#B7C8D0] hover:border-[#14B8A6] hover:text-white"
                : "border-[#CBD5E1] bg-white text-[#334155] hover:border-[#0F766E] hover:text-[#0F2A33]"
            }`}
          >
            {isMini ? (
              <ChevronsRight className="h-4 w-4 text-[#14B8A6]" aria-hidden="true" />
            ) : (
              <>
                <ChevronsLeft className="h-4 w-4 text-[#14B8A6]" aria-hidden="true" />
                <span>Collapse</span>
              </>
            )}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className={`flex h-dvh w-full overflow-hidden ${isDark ? "bg-[#0B1317]" : "bg-[#F5F7F8]"}`}>
      {/* Desktop persistent sidebar: expands (w-64) or collapses to sleek icon rail (w-[68px]) */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-200 ease-out lg:block ${
          collapsed ? "w-[68px]" : "w-64"
        }`}
      >
        <div className="h-dvh w-full">{renderSidebar(collapsed, false)}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-[#091317]/60 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 h-dvh w-72 max-w-[84vw] shadow-2xl">
            {renderSidebar(false, true)}
          </div>
        </div>
      )}

      {/* Main workspace */}
      <div className={`flex min-w-0 flex-1 flex-col overflow-hidden ${isDark ? "bg-[#0B1317]" : "bg-[#F5F7F8]"}`}>
        {/* Clean single top bar with Panel toggle, Title, Language & Light/Dark toggle */}
        <header
          className={`flex h-14 shrink-0 items-center justify-between gap-2 border-b px-3 sm:px-5 safe-top ${
            isDark
              ? "border-[#1F2F37] bg-[#0F181D]"
              : "border-[#E2E8F0]/90 bg-white"
          }`}
        >
          <div className="flex min-w-0 items-center gap-2">
            {/* Mobile menu button */}
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#475569] hover:bg-slate-100 lg:hidden cursor-pointer"
            >
              <PanelLeft className="h-5 w-5" aria-hidden="true" />
            </button>

            {/* Desktop top toggle button (matches reference image 1!) */}
            <button
              type="button"
              onClick={toggleCollapsed}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A] lg:flex cursor-pointer"
            >
              {collapsed ? (
                <PanelLeft className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </button>

            <span className="truncate text-sm font-semibold text-[#0F172A]">{pageTitle}</span>
          </div>

          <div className="flex items-center gap-2">
            {/* Language selector */}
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

            {/* Light / Dark mode toggle */}
            <button
              type="button"
              onClick={toggleTheme}
              title={isDark ? "Switch to light mode" : "Switch to dark mode"}
              aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
              className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors cursor-pointer ${
                isDark
                  ? "border-[#283B45] bg-[#142128] text-[#FBBF24] hover:bg-[#1B2B33]"
                  : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569] hover:bg-slate-100 hover:text-[#0F172A]"
              }`}
            >
              {isDark ? (
                <Sun className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </header>

        {/* Scrollable body */}
        <main className="thin-scroll flex-1 overflow-y-auto px-3 py-4 sm:px-6 sm:py-5 safe-bottom">
          <div className="mx-auto w-full max-w-5xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
