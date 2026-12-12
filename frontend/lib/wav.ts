/** Length of a base64 WAV in ms, read from its header, so spoken words can light up in time with the voice. */
export function wavMs(b64: string | null): number | null {
  if (!b64) return null;
  try {
    const head = atob(b64.slice(0, 64));
    const u32 = (o: number) => head.charCodeAt(o) | (head.charCodeAt(o + 1) << 8) | (head.charCodeAt(o + 2) << 16) | (head.charCodeAt(o + 3) << 24);
    const byteRate = u32(28);
    const bytes = (b64.length * 3) / 4 - 44;
    return byteRate > 0 ? (bytes / byteRate) * 1000 : null;
  } catch { return null; }
}
