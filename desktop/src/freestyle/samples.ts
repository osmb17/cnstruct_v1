// Synthetic barlists for tests and visual checks. No real job data.
import { type Bar, type BarlistDoc, blankBar, emptyDoc } from './barModel'

const bar = (p: Partial<Bar>): Bar => ({ ...blankBar(), ...p })

/** The question for the shop, as a barlist: real bent bars from Caltrans
 *  Structures (default inputs), grouped by how that tool cuts them today. Each
 *  row prints both candidate lengths, because the Inputter does not yet know
 *  which rule a freehand L or U bar should follow. */
function conventionQuestion(d: BarlistDoc): BarlistDoc {
  d.job = { ...d.job, customer: 'Vista Steel (internal)', job_name: 'Question for the shop: bent-bar cut length', job_number: 'Q-1',
    ship_to: 'Not a job. Examples from Caltrans Structures at default inputs.', detailer: '' }
  d.structures = [{ id: 'ded', name: 'Caltrans Structures cuts these at the legs LESS the bend deduction' },
    { id: 'sum', name: 'Caltrans Structures cuts these at the PLAIN SUM of the legs' }]
  const u = (id: string, structureId: string, code: string, qty: string, a: string, b: string, g: string, description: string) =>
    bar({ id, structureId, code, qty, operation: 'bend', shape: 'U', dims: { A: a, B: b, G: g }, description })
  const l = (id: string, structureId: string, code: string, qty: string, a: string, b: string, description: string) =>
    bar({ id, structureId, code, qty, operation: 'bend', shape: 'L', dims: { A: a, B: b }, description })
  d.bars = [
    u('q1', 'ded', '4-60', '14', '1-0', '5-10', '1-0', 'Junction Structure, mark 400. Today: 7-8'),
    l('q2', 'ded', '5-60', '40', '6-8', '1-0', 'GT1 Inlet, mark 500. Today: 7-6 1/2'),
    u('q3', 'ded', '6-60', '110', '3-7', '7-0', '3-7', 'Box Culvert, mark 602. Today: 13-10'),
    u('q4', 'sum', '6-60', '12', '1-0', '4-0', '1-0', 'G2 Inlet, mark 600. Today: 6-0'),
    l('q5', 'sum', '4-60', '16', '7-9', '4-9', 'L Headwall, mark 400. Today: 12-6'),
    u('q6', 'sum', '4-60', '2', '1-6', '2-3', '1-6', 'Rectangular Cage, mark 401. Today: 5-3'),
  ]
  return d
}

/** One customer job with several fabrication units, each its own list. */
function multiUnit(d: BarlistDoc): BarlistDoc {
  d.job = { ...d.job, customer: 'Synthetic Builders Inc.', job_name: 'Sample Road Drainage Tops', job_number: 'T-210',
    ship_to: '1 Example Way, Testville CA 90000', detailer: 'Sample Detailer' }
  d.structures = [{ id: 'top', name: 'Top slab' }, { id: 'wall', name: 'Walls' }, { id: 'extra', name: 'Additional bars' }]
  const unit = (label: string, n: number, long: string, short: string) => [
    bar({ id: `${label}-1`, unit: label, structureId: 'top', code: '3-60', qty: String(8 + n), dims: { L: long }, description: 'Top mat long way @6oc' }),
    bar({ id: `${label}-2`, unit: label, structureId: 'top', code: '3-60', qty: String(10 + n), dims: { L: short }, description: 'Top mat short way @6oc' }),
    bar({ id: `${label}-3`, unit: label, structureId: 'wall', code: '4-60', qty: String(12 + 2 * n), operation: 'bend', shape: 'L',
      dims: { A: '1-0', B: `${3 + n}-6` }, description: 'Wall verts, hook into top' }),
    bar({ id: `${label}-4`, unit: label, structureId: 'wall', code: '4-60', qty: '4', operation: 'bend', shape: 'U',
      dims: { A: '1-0', B: short, G: '1-0' }, description: 'Opening trim U bars' }),
  ]
  d.bars = [...unit('DI-1', 0, '5-6', '3-9'), ...unit('DI-2', 1, '6-0', '3-9'), ...unit('DI-4A', 2, '6-6', '4-3'),
    bar({ id: 'x1', unit: 'Loose bars', structureId: 'extra', code: '4-60', qty: '13', dims: { L: '22-0' },
      description: 'Additional straight bars. Placement not specified: confirm with the contractor' })]
  // Entered from the (synthetic) contract documents. DI-4A has none on purpose:
  // a unit with no verified type or dimensions prints its label and nothing more.
  d.unitInfo = { 'DI-1': { type: 'Drop inlet top, Type A', dims: "5'-6\" x 3'-9\" opening" },
    'DI-2': { type: 'Drop inlet top, Type A', dims: "6'-0\" x 3'-9\" opening" } }
  return d
}

export function sampleDoc(kind: 'sparse' | 'headwall' | 'dense' | 'question' | 'units'): BarlistDoc {
  const d = emptyDoc('2026-11-18')
  d.job = { ...d.job, customer: 'Synthetic Builders Inc.', job_name: 'Test Yard Pole Bases', job_number: 'T-100',
    ship_to: '1 Example Way, Testville CA 90000', detailer: 'Sample Detailer' }
  if (kind === 'question') return conventionQuestion(d)
  if (kind === 'units') return multiUnit(d)
  if (kind === 'sparse') {
    d.structures = [{ id: 'a', name: 'Pole base cages' }, { id: 'b', name: 'Footings' }]
    d.bars = [
      bar({ id: 'b1', code: '5-60', qty: '5', dims: { L: '5-6' }, structureId: 'a', description: 'Verts' }),
      bar({ id: 'b2', code: '5-60', qty: '8', operation: 'bend', shape: 'ring', dims: { OD: '2-6', LAP: '3-0' }, manualCut: '10-10',
        structureId: 'a', description: 'First 6in @3in OC and after that @12in OC' }),
      bar({ id: 'b3', code: '4-60', qty: '2', operation: 'bend', shape: 'U', dims: { A: '1-0', B: '2-5', G: '1-0' }, structureId: 'a',
        description: 'Rack brace' }),
      bar({ id: 'b4', code: '4-60', qty: '12', operation: 'bend', shape: 'L', dims: { A: '1-0', B: '4-0' }, structureId: 'b',
        description: 'Dowels @12oc' }),
    ]
    return d
  }
  if (kind === 'headwall') {
    d.job.job_name = 'Straight Headwall 5ft tall 8ft long'
    const rows: [string, string, string, string][] = [['13', '5-60', '5-0', 'Top invert (D bars) transverse @8oc'],
      ['9', '4-60', '5-0', 'Transverse footing @12oc'], ['16', '4-60', '7-6', '@12oc invert longitudinals'],
      ['14', '4-60', '7-8', '@12oc wall longitudinals'], ['3', '5-60', '7-8', '3 top of wall'], ['9', '4-60', '6-7', 'Vert @12oc']]
    d.bars = rows.map(([qty, code, len, description], i) => bar({ id: `h${i}`, code, qty, dims: { L: len }, description }))
    d.bars.push(bar({ id: 'h8', code: '4-60', qty: '4', operation: 'bend', shape: 'U', dims: { A: '0-4.5', B: '0-5', G: '0-4.5' },
      description: 'Wall spreaders (every 4ft)' }))
    return d
  }
  d.job.job_name = 'Synthetic Collector Line'
  d.structures = ['Top slab', 'Walls', 'Invert', 'Collars'].map((name, i) => ({ id: `s${i}`, name }))
  const sizes = ['4-60', '5-60', '6-60', '5-60', '8-60']
  d.bars = Array.from({ length: 46 }, (_, i) => {
    const structureId = `s${i % 4}`, code = sizes[i % 5], qty = String(12 + ((i * 37) % 400)), id = `d${i}`
    if (i % 3 === 0) return bar({ id, code, qty, structureId, dims: { L: `${6 + (i % 14)}-${(i * 3) % 12}` }, description: `@12oc long. run ${i + 1}` })
    if (i % 3 === 1) {
      return bar({ id, code, qty, structureId, operation: 'bend', shape: 'U', description: `@12oc ${i % 2 ? 'top' : 'bottom'} u bar, alternate lap`,
        dims: { A: `${1 + (i % 5)}-0`, B: `${2 + (i % 4)}-${(i * 5) % 12}`, G: `${1 + (i % 5)}-0` } })
    }
    return bar({ id, code, qty, structureId, operation: 'bend', shape: 'L', dims: { A: '1-6', B: `${3 + (i % 6)}-0` },
      description: 'Corner bars each end, hook down into the footing key' })
  })
  return d
}
