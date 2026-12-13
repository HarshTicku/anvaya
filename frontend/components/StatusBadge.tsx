const DOT: Record<string, string> = {
  taken: "bg-emerald-500",
  missed: "bg-red-500",
  partial: "bg-amber-500",
  unclear: "bg-amber-300",
  pending: "bg-zinc-300",
};
const TEXT: Record<string, string> = {
  taken: "text-zinc-700",
  missed: "text-red-700",
  partial: "text-amber-700",
  unclear: "text-zinc-600",
  pending: "text-zinc-400",
};

export default function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-[13px] ${TEXT[status] || TEXT.pending}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${DOT[status] || DOT.pending}`} />
      {status}
    </span>
  );
}

export const REASON_LABEL: Record<string, string> = {
  forgot: "forgot", side_effect: "side effect", ran_out: "ran out", felt_fine: "felt fine", other: "other reason",
  refused: "does not want to take it", not_given: "reason not given",
};
