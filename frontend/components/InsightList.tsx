import Icon from "@/components/Icon";
import type { Insight } from "@/lib/api";

/** Patterns found across recent calls. Observations only: the detail line says what was seen and when. */
export default function InsightList({ items, compact = false }: { items: Insight[]; compact?: boolean }) {
  if (items.length === 0) return <p className="text-sm text-zinc-400">Nothing unusual in the last 14 days.</p>;
  return (
    <ul className={compact ? "space-y-1.5" : "space-y-2"}>
      {items.map((i) => (
        <li key={`${i.kind}-${i.medicine_id ?? ""}-${i.title}`}
            className={`flex gap-2.5 border-l-2 pl-3 ${i.level === "watch" ? "border-amber-500" : "border-zinc-300"}`}>
          {!compact && (
            <Icon name={i.level === "watch" ? "alert" : "calendar"} size={14}
                  className={`mt-0.5 shrink-0 ${i.level === "watch" ? "text-amber-600" : "text-zinc-400"}`} />
          )}
          <div className="min-w-0">
            <div className={`font-medium ${compact ? "" : "text-sm"} text-zinc-900`}>{i.title}</div>
            <div className={`${compact ? "text-[11.5px]" : "text-[13px]"} text-zinc-500`}>{i.detail}</div>
          </div>
        </li>
      ))}
    </ul>
  );
}
