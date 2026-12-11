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
