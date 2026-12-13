// Feature flags, read at build time (NEXT_PUBLIC_* values are baked into the bundle by `next build`).

/** "Ask Anvaya", the family's voice assistant. On unless NEXT_PUBLIC_ASK_ANVAYA is 0, false, off or no.
 *  Off hides every way in: the sidebar button, the dashboard's "Ask Anvaya" and "Hear today" buttons,
 *  the ⌘K / Ctrl+K shortcut and the home page showcase. */
export const ASK_ANVAYA = !["0", "false", "off", "no"].includes(
  (process.env.NEXT_PUBLIC_ASK_ANVAYA ?? "").trim().toLowerCase(),
);
