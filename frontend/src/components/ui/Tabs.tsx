import type { ReactNode } from "react";

export interface TabOption<T extends string> {
  value: T;
  label: string;
  count?: number;
  icon?: ReactNode;
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  label = "Section navigation",
}: {
  tabs: TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  label?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={label}
      className="thin-scroll flex gap-1 overflow-x-auto border-b border-[#E2E8F0] pb-px"
    >
      {tabs.map((tab) => {
        const active = tab.value === value;
        return (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.value)}
            className={`inline-flex min-h-[44px] shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors cursor-pointer ${
              active
                ? "border-[#0F766E] text-[#0F2A33]"
                : "border-transparent text-[#64748B] hover:border-slate-300 hover:text-[#0F172A]"
            }`}
          >
            {tab.icon && <span className="shrink-0">{tab.icon}</span>}
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span
                className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold tabular-nums ${
                  active ? "bg-[#E6F6F4] text-[#0F766E]" : "bg-slate-100 text-[#64748B]"
                }`}
              >
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
