import { createWorker, PSM, type Word } from 'tesseract.js'

// Tag OCR — runs entirely in the browser.
//
// Tesseract compiled to WASM, so a photographed tag is read on the operator's
// own phone. Nothing is uploaded: no API cost, no server compute, and 20 photos
// never touch the API machine's memory.
//
// The read is a DRAFT. Everything it produces lands in the editable tag table
// for the operator to correct, so an imperfect read costs a keystroke, never a
// wrong cut. Nothing here is trusted enough to plan from unreviewed.

export interface TagScan {
  mark: string
  size: string
  length: string
  qty: string
  confidence: number          // 0-100, Tesseract's own average
  anchored: boolean           // true when the form's printed labels were found
  raw: string
}

const BAR_SIZES = [3, 4, 5, 6, 7, 8, 9, 10, 11]

// ── Preprocessing ───────────────────────────────────────────────────────────
// A phone photo of a tag is large, colour, and unevenly lit. Tesseract does far
// better on a downscaled, grey, contrast-stretched image, and the downscale
// also keeps the WASM run fast enough to sit through on a phone.

async function loadImage(file: File): Promise<HTMLImageElement> {
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('Could not read that image.'))
      img.src = url
    })
    return img
  } finally {
    // Revoke on the next tick: Safari needs the URL alive through decode.
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }
}

export async function preprocess(file: File, maxDim = 1800): Promise<HTMLCanvasElement> {
  const img = await loadImage(file)
  const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight))
  const w = Math.max(1, Math.round(img.naturalWidth * scale))
  const h = Math.max(1, Math.round(img.naturalHeight * scale))

  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('Canvas unavailable in this browser.')
  ctx.drawImage(img, 0, 0, w, h)

  const px = ctx.getImageData(0, 0, w, h)
  const d = px.data

  // Grey via luminance, tracking the range as we go.
  let lo = 255
  let hi = 0
  const grey = new Uint8ClampedArray(w * h)
  for (let i = 0, p = 0; i < d.length; i += 4, p++) {
    const g = (d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114) | 0
    grey[p] = g
    if (g < lo) lo = g
    if (g > hi) hi = g
  }

  // Contrast stretch. Guard the degenerate flat image so we never divide by 0.
  const span = Math.max(1, hi - lo)
  for (let i = 0, p = 0; i < d.length; i += 4, p++) {
    const v = ((grey[p] - lo) * 255) / span
    d[i] = d[i + 1] = d[i + 2] = v
  }
  ctx.putImageData(px, 0, 0)
  return canvas
}

// ── Field extraction ────────────────────────────────────────────────────────
// The tag is a printed FORM, so its labels are landmarks. Find "SIZE" and the
// value is the token under it. That beats regexing the whole page, which cannot
// tell a length from a job number.

const clean = (s: string) => s.toUpperCase().replace(/[^A-Z0-9#'"./-]/g, '')

/** Tolerates one wrong character, which OCR on a shop photo produces constantly. */
function looksLike(word: string, label: string): boolean {
  const w = word.replace(/[^A-Z]/g, '')
  if (!w) return false
  if (w === label || w.startsWith(label) || label.startsWith(w)) return w.length >= 3
  if (Math.abs(w.length - label.length) > 1) return false
  let diff = 0
  for (let i = 0, j = 0; i < w.length && j < label.length; i++, j++) {
    if (w[i] !== label[j]) {
      if (++diff > 1) return false
    }
  }
  return diff <= 1 && w.length >= 4
}

function valueUnder(words: Word[], anchor: Word): Word[] {
  const ax0 = anchor.bbox.x0
  const ah = Math.max(1, anchor.bbox.y1 - anchor.bbox.y0)
  // The value sits in the same column, below the label, within a few line
  // heights. Column width is generous because values are often wider than
  // their label and can start slightly left of it.
  const colLeft = ax0 - ah * 1.5
  const colRight = anchor.bbox.x1 + ah * 8
  return words
    .filter((w) => {
      if (w === anchor) return false
      const cx = (w.bbox.x0 + w.bbox.x1) / 2
      return (
        w.bbox.y0 >= anchor.bbox.y1 - ah * 0.3 &&
        w.bbox.y0 <= anchor.bbox.y1 + ah * 4 &&
        cx >= colLeft &&
        cx <= colRight
      )
    })
    .sort((a, b) => a.bbox.y0 - b.bbox.y0 || a.bbox.x0 - b.bbox.x0)
}

function parseSize(tokens: string[], requireHash = false): string {
  for (const t of tokens) {
    const m = requireHash ? /#\s*(\d{1,2})\b/.exec(t) : /#?\s*(\d{1,2})\b/.exec(t)
    if (m) {
      const n = parseInt(m[1], 10)
      if (BAR_SIZES.includes(n)) return `#${n}`
    }
  }
  return ''
}

function parseLength(tokens: string[]): string {
  for (const t of tokens) {
    // Feet-inches as printed on a tag: 1-05, 5'-6", 12-4, 5'6
    const m = /(\d{1,3})\s*['′]?\s*-\s*(\d{1,2})(?:\s+(\d)\/(\d))?/.exec(t)
    if (m) {
      const inches = m[3] ? `${+m[2]} ${m[3]}/${m[4]}` : String(+m[2])
      return `${+m[1]}-${inches}`
    }
    const feetOnly = /^(\d{1,3})['′]$/.exec(t)
    if (feetOnly) return `${+feetOnly[1]}-0`
  }
  return ''
}

function parseQty(tokens: string[]): string {
  for (const t of tokens) {
    const m = /^(\d{1,4})$/.exec(t)
    if (m) return String(parseInt(m[1], 10))
  }
  return ''
}

export function extractFields(words: Word[], raw: string, confidence: number): TagScan {
  const usable = words.filter((w) => w.text && w.text.trim())
  const anchors: Record<string, Word | undefined> = {}
  for (const label of ['QUANTITY', 'SIZE', 'LENGTH', 'MARK']) {
    anchors[label] = usable.find((w) => looksLike(clean(w.text), label))
  }
  const anchored = Boolean(anchors.SIZE || anchors.LENGTH || anchors.QUANTITY)

  const under = (label: string) =>
    anchors[label] ? valueUnder(usable, anchors[label]!).map((w) => clean(w.text)) : []

  let size = parseSize(under('SIZE'))
  let length = parseLength(under('LENGTH'))
  let qty = parseQty(under('QUANTITY'))
  const markTokens = under('MARK')
  const mark = markTokens.length ? markTokens[0].slice(0, 12) : ''

  // Fill whatever the labels did not yield by scanning every token. This runs
  // per FIELD, not only when all three failed: on a real photo it is normal for
  // SIZE to be unreadable while LENGTH comes through cleanly.
  //
  // What we are willing to guess at differs by field, because a wrong value is
  // worse than a blank — a blank forces the operator to look at the tag, a
  // wrong number can pass review and get cut.
  //   size   only with a literal '#'. A bare "7" is just as likely to be the
  //          BID ITEM field, and #3-#11 overlaps those numbers exactly.
  //   length the feet-inches shape is distinctive enough to trust.
  //   qty    never guessed. A standalone integer is indistinguishable from
  //          GRADE (60!), LOT# or BID ITEM sitting in the row above.
  if (!size || !length) {
    const all = usable.map((w) => clean(w.text)).filter(Boolean)
    if (!size) size = parseSize(all, true)
    if (!length) length = parseLength(all)
  }

  return { mark, size, length, qty, confidence, anchored, raw }
}

// ── Driver ──────────────────────────────────────────────────────────────────

export type OcrProgress = (done: number, total: number, note: string) => void

/**
 * Read a batch of tag photos. One worker is created for the whole batch — the
 * language data is a multi-megabyte download, so per-image workers would refetch
 * it every time.
 */
export async function scanTags(files: File[], onProgress?: OcrProgress): Promise<TagScan[]> {
  if (!files.length) return []
  onProgress?.(0, files.length, 'Loading the text engine…')

  const worker = await createWorker('eng')
  try {
    // A tag is a FORM, not prose. Tesseract's default segmentation assumes one
    // flowing block and, on a boxed layout, locks onto a single flow and drops
    // the rest — it was reading the printed labels and discarding every value,
    // even though the values are bolder and larger. Sparse mode finds text
    // wherever it sits instead of inferring a reading order.
    await worker.setParameters({ tessedit_pageseg_mode: PSM.SPARSE_TEXT })

    const out: TagScan[] = []
    for (let i = 0; i < files.length; i++) {
      onProgress?.(i, files.length, `Reading tag ${i + 1} of ${files.length}…`)
      const canvas = await preprocess(files[i])
      const { data } = await worker.recognize(canvas, {}, { text: true, blocks: true })

      const words: Word[] = []
      for (const b of data.blocks ?? []) {
        for (const p of b.paragraphs ?? []) {
          for (const l of p.lines ?? []) {
            for (const w of l.words ?? []) words.push(w)
          }
        }
      }
      out.push(extractFields(words, data.text ?? '', Math.round(data.confidence ?? 0)))
    }
    onProgress?.(files.length, files.length, 'Done')
    return out
  } finally {
    await worker.terminate()
  }
}

// ── Vision fallback ─────────────────────────────────────────────────────────

/**
 * Downscale a photo for the paid vision reader.
 *
 * Kept in COLOUR and separate from preprocess(): the greyscale contrast stretch
 * that helps Tesseract throws away information a vision model can use, and this
 * path is billed per image, so it is worth sending the better picture.
 */
export async function toUploadDataUrl(
  file: File,
  maxDim = 1600,
  quality = 0.82,
): Promise<string> {
  const img = await loadImage(file)
  const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale))
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale))
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas unavailable in this browser.')
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
  return canvas.toDataURL('image/jpeg', quality)
}
