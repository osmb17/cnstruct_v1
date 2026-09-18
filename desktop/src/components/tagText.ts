// The two lines a bar tag carries on the drawing, hand-mark style:
//
//     MK 504
//     A-bars @5oc
//
// Mirrors web/pdf_shopdrawings.short_note / spacing_of so the screen and the
// printed sheet say the same thing about the same bar. The spacing comes from
// the placement note, or failing that from the bar's own Notes column.

const SP_RE = /@\s*([\d.]+)\s*"?\s*(?:oc|o\.c\.)/i
const STOPS = [' over ', ' in the ', ' at the ', ' on the ', ' below the ',
               ' above the ', ' of the ', ' the lateral', ' between ', ' carrying ',
               ' along ', ' across ']
const ABBREV: [string, string][] = [
  ['longitudinals', 'long'], ['longitudinal', 'long'], ['verticals', 'verts'],
  ['horizontals', 'horiz'], ['transverse', 'transv'], ['HP1 hoops', 'hoop'],
  ['HP2 hoops', 'notched hoop'],
  ['additional bars each side', "add'l bars each side"],
  ['stirrups above and below', 'stirrups above/below'],
]

export function spacingOf(...texts: (string | undefined | null)[]): string {
  for (const t of texts) {
    const m = SP_RE.exec(t ?? '')
    if (m) return `@${m[1].replace(/0+$/, '').replace(/\.$/, '')}oc`
  }
  return ''
}

export function shortNote(note: string | undefined, barNotes?: string | null): string {
  if (!note) return ''
  // the bar's own Notes column is the live schedule value; it wins
  const sp = spacingOf(barNotes, note)
  let head = note.split(/[,(]/)[0].split('@')[0]
  for (const [long, short] of ABBREV) head = head.split(long).join(short)
  const low = head.toLowerCase()
  for (const stop of STOPS) {
    const k = low.indexOf(stop)
    if (k > 0) { head = head.slice(0, k); break }
  }
  head = head.replace(/\b([ABab]) bars\b/g, (_m, l) => `${l}-bars`).trim()
  head = head.slice(0, 22).trimEnd()
  return sp ? `${head} ${sp}`.trim() : head
}
