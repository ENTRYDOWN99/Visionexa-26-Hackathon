import { MessageSquare, RefreshCw, Shield, User } from "lucide-react";
import type { TicketEvent } from "../../lib/api";
import { formatDateTime } from "../../lib/format";

export function TicketTimeline({ events }: { events: TicketEvent[] }) {
  if (events.length === 0) {
    return <p className="text-xs text-[#64748B]">No activity recorded yet.</p>;
  }

  return (
    <ol className="relative space-y-4 border-l-2 border-[#E2E8F0] pl-5">
      {events.map((ev) => {
        const isStaff = ev.actor_role === "staff" || ev.actor_role === "admin";
        const Icon =
          ev.event_type === "status_change"
            ? RefreshCw
            : isStaff
              ? Shield
              : ev.event_type === "reply"
                ? MessageSquare
                : User;

        return (
          <li key={ev.event_id} className="relative">
            <span
              className={`absolute -left-[29px] flex h-6 w-6 items-center justify-center rounded-full border-2 border-white ${
                isStaff ? "bg-[#0F2A33] text-white" : "bg-[#E6F6F4] text-[#0F2A33]"
              }`}
              aria-hidden="true"
            >
              <Icon className="h-3 w-3" />
            </span>
            <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-[#0F172A] capitalize">
                  {ev.actor_role} · <span className="font-normal text-[#64748B]">{ev.event_type.replace(/_/g, " ")}</span>
                </span>
                <time className="text-[11px] text-[#64748B]" dateTime={ev.created_at}>
                  {formatDateTime(ev.created_at)}
                </time>
              </div>
              <p className="mt-1.5 whitespace-pre-wrap break-words text-sm leading-relaxed text-[#1E293B]">
                {ev.body}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
