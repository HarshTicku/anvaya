/** Text for the browser's own voice (used only when the server sends no audio).
 *
 *  Some browser voices read punctuation aloud ("le li question mark", "Namaste dot"), especially a
 *  Hindi voice reading romanised Hindi. So each sentence is spoken as its own utterance with the
 *  punctuation taken out: the gap between utterances is the pause. Commas stay (voices pause on them),
 *  decimals stay ("2.5") and apostrophes inside words stay ("don't"). */
export function speechChunks(text: string): string[] {
  return text
    .split(/(?<=[?!।…]|(?<!\d)\.(?!\d))\s+|\s+[—–-]\s+|\s*[—–]\s*/)
    .map((s) =>
      s
        .replace(/[?!।…—–"“”()]/g, " ")
        .replace(/(?<!\d)\.|\.(?!\d)/g, " ")
        .replace(/(^|\s)['‘’]+|['‘’]+(?=\s|$)/g, "$1")
        .replace(/\s+/g, " ")
        .replace(/\s+,/g, ",")
        .replace(/^[,\s]+|[,\s]+$/g, ""),
    )
    .filter(Boolean);
}
import { languageInfo } from "./languages";

type VoiceLike = { name: string; lang: string; localService: boolean };

/** The most natural browser voice for a language. The built-in compact voices (macOS "Lekha",
 *  "Vani") sound robotic; Chrome's online "Google हिन्दी" and downloaded Premium/Enhanced/Neural
 *  voices sound far more human, so those come first. */
export function pickVoice<V extends VoiceLike>(voices: V[], tag: string, lang: string): V | undefined {
  const norm = (l: string) => l.replace("_", "-").toLowerCase();
  const exact = voices.filter((x) => norm(x.lang) === tag.toLowerCase());
  let pool = exact.length ? exact : voices.filter((x) => norm(x.lang).startsWith(lang));
  const standIn = languageInfo(lang)?.voice_fallback; // e.g. no Marathi voice: Hindi reads it far better than English
  if (!pool.length && standIn) pool = voices.filter((x) => norm(x.lang).startsWith(standIn));
  const score = (x: V) =>
    (/premium|enhanced|neural|natural/i.test(x.name) ? 4 : 0) + (/google|microsoft/i.test(x.name) ? 2 : 0) + (x.localService ? 0 : 1);
  return [...pool].sort((a, b) => score(b) - score(a))[0];
}
