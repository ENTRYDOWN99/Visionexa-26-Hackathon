import { useEffect, type ReactNode } from "react";
import { GraduationCap, LogOut, X } from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  icon: ReactNode;
  badge?: number;
}

export interface SidebarProps {
  portalLabel: string;
  userLine: string;
  roleLabel: string;
  items: NavItem[];
  currentPath: string;
  onNavigate: (path: string) => void;
  onSignOut: () => void;
  footerLink?: { label: string; path: string };
  mobileOpen: boolean;
  onMobileClose: () => void;
}

function SidebarContent({
  portalLabel,
  userLine,
  roleLabel,
  items,
  currentPath,
  onNavigate,
  onSignOut,
  footerLink,
  onMobileClose,
}: Omit<SidebarProps, "mobileOpen">) {
  const go = (path: string) => {
    onMobileClose();
    onNavigate(path);
  };

  return (
    <div className="flex h-full flex-col bg-white border-r border-[#E2E8F0]">
      {/* Brand header */}
      <div className="flex h-16 shrink-0 items-center justify-between gap-2 border-b border-[#E2E8F0] px-4">
        <button
          type="button"
          onClick={() => go("/")}
          className="flex min-w-0 items-center gap-2.5 text-left cursor-pointer"
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#0F2A33] text-white">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold text-[#0F172A] leading-tight">
              AI Student Assist
            </span>
            <span className="block truncate text-[11px] font-medium text-[#64748B]">
              {portalLabel}
            </span>
          </span>
        </button>
        <button
          type="button"
          onClick={onMobileClose}
          aria-label="Close sidebar"
          className="flex h-9 w-9 items-center justify-center rounded-lg text-[#64748B] hover:bg-slate-100 lg:hidden cursor-pointer"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {/* Nav links */}
      <nav aria-label={portalLabel} className="thin-scroll flex-1 overflow-y-auto px-3 py-4">
        <ul className="space-y-1">
          {items.map((item) => {
            const active = currentPath === item.path;
            return (
              <li key={item.path}>
                <button
                  type="button"
                  onClick={() => go(item.path)}
                  aria-current={active ? "page" : undefined}
                  className={`relative flex min-h-[44px] w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-sm font-medium transition-all cursor-pointer ${
                    active
                      ? "bg-[#E6F6F4] text-[#0F2A33] shadow-[inset_3px_0_0_0_#0F766E]"
                      : "text-[#475569] hover:bg-slate-50 hover:text-[#0F172A]"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <span className={active ? "text-[#0F766E]" : "text-[#64748B]"}>{item.icon}</span>
                    <span className="truncate">{item.label}</span>
                  </span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span className="rounded-md bg-[#0F2A33] px-1.5 py-0.5 text-[11px] font-semibold text-white tabular-nums">
                      {item.badge}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Footer / account */}
      <div className="shrink-0 border-t border-[#E2E8F0] p-3 safe-bottom">
        {footerLink && (
          <button
            type="button"
            onClick={() => go(footerLink.path)}
            className="mb-2 flex min-h-[40px] w-full items-center justify-center rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-medium text-[#334155] hover:bg-slate-100 cursor-pointer"
          >
            {footerLink.label}
          </button>
        )}
        <div className="mb-2 flex items-center gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0F2A33] text-xs font-bold uppercase text-white">
            {userLine.trim().slice(0, 1) || "U"}
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[#0F172A]">{userLine}</p>
            <p className="text-[11px] font-medium text-[#64748B]">{roleLabel}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            onMobileClose();
            onSignOut();
          }}
          className="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#334155] hover:bg-red-50 hover:border-red-200 hover:text-[#DC2626] transition-colors cursor-pointer"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );
}

export function ResponsiveSidebar(props: SidebarProps) {
  const { mobileOpen, onMobileClose } = props;

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onMobileClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen, onMobileClose]);

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="sticky top-0 h-dvh">
          <SidebarContent {...props} />
        </div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true" aria-label={props.portalLabel}>
          <div
            className="fixed inset-0 bg-[#0F172A]/45"
            onClick={onMobileClose}
            aria-hidden="true"
          />
          <div className="relative z-10 h-dvh w-72 max-w-[85vw] shadow-xl">
            <SidebarContent {...props} />
          </div>
        </div>
      )}
    </>
  );
}
