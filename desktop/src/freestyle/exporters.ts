// Bar Entry: PDF and CSV.
//
// The PDF is written directly from the page primitives the preview shows:
// vector lines, circles and text in the standard Helvetica fonts. Nothing is
// rasterised and nothing is laid out a second time.
import { type BarlistDoc, STATUS_LABEL, codeConfirmed, formatFeetInches } from './barModel'
import { type Prim, printable, textWidth } from './barDrawing'
import { type Layout, PAGE } from './layout'

const n = (v: number) => (Math.round(v * 100) / 100).toString()
const esc = (s: string) => printable(s).replace(/([\\()])/g, '\\$1')

function pageStream(prims: Prim[]): string {
  const y = (v: number) => PAGE.h - v                      // PDF origin is bottom-left
  const ops: string[] = []
  for (const p of prims) {
    if (p.t === 'text') {
      const w = textWidth(p.text, p.size, p.bold)
      const x = p.anchor === 'middle' ? p.x - w / 2 : p.anchor === 'end' ? p.x - w : p.x
      ops.push(`${p.white ? '1' : p.gray ? '0.42' : '0'} g BT /${p.bold ? 'F2' : 'F1'} ${n(p.size)} Tf ${n(x)} ${n(y(p.y))} Td (${esc(p.text)}) Tj ET`)
      continue
    }
    if (p.t === 'rect') {
      ops.push(`${n(p.shade)} g ${n(p.x)} ${n(y(p.y + p.h))} ${n(p.w)} ${n(p.h)} re f`)
      continue
    }
    const pen = `${'gray' in p && p.gray ? '0.7' : '0'} G ${n(p.w)} w ${'dash' in p && p.dash ? '[4 3] 0 d' : '[] 0 d'}`
    if (p.t === 'poly') {
      // round joins and caps, as the preview draws them
      ops.push(`${pen} 1 j 1 J ${p.pts.map((q, i) => `${n(q[0])} ${n(y(q[1]))} ${i ? 'l' : 'm'}`).join(' ')} S 0 j 0 J`)
    } else if (p.t === 'line') {
      ops.push(`${pen} ${n(p.x1)} ${n(y(p.y1))} m ${n(p.x2)} ${n(y(p.y2))} l S`)
    } else {
      const k = 0.5523 * p.r, cx = p.cx, cy = y(p.cy), r = p.r
      ops.push(`${pen} ${n(cx + r)} ${n(cy)} m `
        + `${n(cx + r)} ${n(cy + k)} ${n(cx + k)} ${n(cy + r)} ${n(cx)} ${n(cy + r)} c `
        + `${n(cx - k)} ${n(cy + r)} ${n(cx - r)} ${n(cy + k)} ${n(cx - r)} ${n(cy)} c `
        + `${n(cx - r)} ${n(cy - k)} ${n(cx - k)} ${n(cy - r)} ${n(cx)} ${n(cy - r)} c `
        + `${n(cx + k)} ${n(cy - r)} ${n(cx + r)} ${n(cy - k)} ${n(cx + r)} ${n(cy)} c S`)
    }
  }
  return ops.join('\n')
}

/** A complete PDF 1.4 file. Content streams are left uncompressed: a barlist
 *  is a few kilobytes, and readable streams can be checked in tests. */
export function buildPdf(layout: Layout, title: string): Uint8Array {
  const objs: string[] = []
  const add = (body: string) => { objs.push(body); return objs.length }
  const catalog = add('')                                  // filled in below
  const pagesId = add('')
  const f1 = add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>')
  const f2 = add('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>')
  const kids: number[] = []
  for (const prims of layout.pages) {
    const s = pageStream(prims)
    const content = add(`<< /Length ${s.length} >>\nstream\n${s}\nendstream`)
    kids.push(add(`<< /Type /Page /Parent ${pagesId} 0 R /MediaBox [0 0 ${PAGE.w} ${PAGE.h}] `
      + `/Resources << /Font << /F1 ${f1} 0 R /F2 ${f2} 0 R >> >> /Contents ${content} 0 R >>`))
  }
  objs[catalog - 1] = `<< /Type /Catalog /Pages ${pagesId} 0 R >>`
  objs[pagesId - 1] = `<< /Type /Pages /Kids [${kids.map((k) => `${k} 0 R`).join(' ')}] /Count ${kids.length} >>`
  const info = add(`<< /Title (${esc(title)}) /Producer (CNSTRUCT Bar Entry) >>`)

  let out = '%PDF-1.4\n'
  const offsets: number[] = []
  objs.forEach((body, i) => { offsets.push(out.length); out += `${i + 1} 0 obj\n${body}\nendobj\n` })
  const xref = out.length
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`
  out += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')
  out += `trailer\n<< /Size ${objs.length + 1} /Root ${catalog} 0 R /Info ${info} 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  const bytes = new Uint8Array(out.length)                // every character is ASCII by construction
  for (let i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i)
  return bytes
}

const cell = (v: string | number | null): string => {
  const s = v === null ? '' : String(v)
  // A leading = + - @ would be run as a formula by a spreadsheet: neutralise it.
  const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s
  return /[",\n\r]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe
}

/** Structured bar data with the calculation status of every row. A generic
 *  CSV: it is not an import format for Pinnacle, aSa or any other system. */
export function buildCsv(doc: BarlistDoc, layout: Layout): string {
  // Every letter the Standards chart uses, so no entered leg is dropped. Spiral
  // turns are counts, not inches: they go in `turns` (e.g. "D=2 E=2 J=38").
  const dimKeys = ['L', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'J', 'K', 'O', 'R', 'OD', 'LAP']
  const head = ['unit', 'mark', 'qty', 'bar_code', 'size', 'grade', 'operation', 'shape', 'bend_type',
    ...dimKeys.map((k) => `dim_${k}_in`), 'turns', 'cut_length_in', 'cut_length', 'cut_source', 'bend_deduction_in',
    'cut_plain_sum_in', 'cut_rule', 'bar_code_convention',
    'structure', 'description', 'unit_weight_lb_ft', 'weight_lb', 'weight_is_final', 'status']
  const inches = (v: number | null | undefined) => (v == null ? '' : String(v / 16))
  const rows = layout.evals.map((e) => [
    (e.bar.unit ?? '').trim(),
    e.bar.mark.trim() || layout.marks[e.bar.id] || '', e.qty, e.bar.code.trim(), e.size !== null ? `#${e.size}` : '', e.grade,
    e.bar.operation, e.spec.id, e.bendType,
    // Each leg under the letter the bend type prints it as (type 17: B, C, D, no A or G).
    ...dimKeys.map((k) => { const p = e.printed.find((x) => x.letter === k); return inches(p ? e.dims16[p.key] : null) }),
    Object.entries(e.counts).filter(([, v]) => v != null).map(([k, v]) => `${k}=${v}`).join(' '),
    inches(e.cut16), e.cut16 !== null ? formatFeetInches(e.cut16) : '',
    e.cutSource, inches(e.deduction16), inches(e.cutPlain16),
    e.cutPending ? 'NOT CONFIRMED: deduction or plain sum' : e.cutSource === 'manual' ? 'entered by hand' : 'confirmed',
    codeConfirmed(e.bar.code) ? 'confirmed' : 'read as size-grade; code catalog pending',
    doc.structures.find((s) => s.id === e.bar.structureId)?.name ?? '',
    e.bar.description, e.unitWeight, e.weight, e.weight !== null ? (e.weightFinal ? 'yes' : 'no (estimate)') : '',
    STATUS_LABEL[e.status],
  ])
  return [head, ...rows].map((r) => r.map(cell).join(',')).join('\r\n') + '\r\n'
}

export function download(name: string, data: Uint8Array | string, type: string): void {
  const url = URL.createObjectURL(new Blob([data as BlobPart], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
