import { useState, type ReactNode } from "react";
import { Menu } from "lucide-react";
import { ResponsiveSidebar, type NavItem } from "./ResponsiveSidebar";

export function AppShell({
  portalLabel,
  userLine,
  roleLabel,
  items,
  currentPath,
  onNavigate,
  onSignOut,
  footerLink,
  children,
}: {
  portalLabel: string;
  userLine: string;
  roleLabel: string;
  items: NavItem[];
  currentPath: string;
  onNavigate: (path: string) => void;
  onSignOut: () => void;
  footerLink?: { label: string; path: string };
  children: ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const currentLabel = items.find((i) => i.path === currentPath)?.label ?? portalLabel;

  return (
    <div className="flex min-h-dvh w-full bg-[#F8FAFC]">
      <ResponsiveSidebar
        portalLabel={portalLabel}
        userLine={userLine}
        roleLabel={roleLabel}
        items={items}
        currentPath={currentPath}
        onNavigate={onNavigate}
        onSignOut={onSignOut}
        footerLink={footerLink}
        mobileOpen={mobileOpen}
        onMobileClose={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact mobile/tablet top bar */}
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-2 border-b border-[#E2E8F0] bg-white px-3 lg:hidden safe-top">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open menu"
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-[#0F172A] hover:bg-slate-100 cursor-pointer"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <span className="truncate text-sm font-semibold text-[#0F172A]">{currentLabel}</span>
          </div>
          <span className="shrink-0 rounded-md bg-[#E6F6F4] px-2 py-0.5 text-[11px] font-semibold text-[#0F2A33]">
            {roleLabel}
          </span>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-3 py-5 sm:px-6 sm:py-6 safe-bottom">
          {children}
        </main>
      </div>
    </div>
  );
}
