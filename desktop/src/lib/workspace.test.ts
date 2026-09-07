// The logic behind the Classic setup → detailing layout.
import { describe, it, expect } from 'vitest'
import {
  SPLIT_DEFAULT, SPLIT_MAX, SPLIT_MIN, clampSplit, compactTerm, displayValue,
  formatChip, isDetailing, readSplit, summarizeInputs, writeSplit,
} from './workspace'
import type { FormState, FormValue, GenerateResult, InputField } from '../types'

const field = (over: Partial<InputField> & { name: string }): InputField => ({
  dtype: 'str',
  label: over.name,
  min: null,
  max: null,
  choices: null,
  choice_labels: null,
  default: '',
  hint: '',
  group: '',
  is_feet_inches: false,
  ...over,
})

const result = (over: Partial<GenerateResult> = {}): GenerateResult => ({
  template: 'G2 Expanded Inlet',
  bars: [],
  total_weight_lb: 0,
  mark_count: 0,
  total_bars: 0,
  warnings: [],
  log: [],
  ...over,
})

describe('isDetailing', () => {
  it('stays in setup with no barlist', () => {
    expect(isDetailing(null)).toBe(false)
    expect(isDetailing(undefined)).toBe(false)
  })

  it('stays in setup when the engine returned no bars', () => {
    expect(isDetailing(result({ bars: [] }))).toBe(false)
  })

  it('enters detailing on a generated barlist', () => {
    const bars = [{ mark: 'HP1' }] as unknown as GenerateResult['bars']
    expect(isDetailing(result({ bars }))).toBe(true)
  })
})

describe('clampSplit', () => {
  it('keeps a sane fraction as given', () => {
    expect(clampSplit(0.5)).toBe(0.5)
  })

  it('never lets either pane collapse into a strip', () => {
    expect(clampSplit(0)).toBe(SPLIT_MIN)
    expect(clampSplit(-3)).toBe(SPLIT_MIN)
    expect(clampSplit(1)).toBe(SPLIT_MAX)
    expect(clampSplit(42)).toBe(SPLIT_MAX)
  })

  it('falls back to the default on junk', () => {
    expect(clampSplit(NaN)).toBe(SPLIT_DEFAULT)
    expect(clampSplit(Infinity)).toBe(SPLIT_DEFAULT)
  })

  it('gives the drawing the larger share by default', () => {
    expect(SPLIT_DEFAULT).toBeGreaterThan(0.5)
  })
})

describe('split persistence', () => {
  const store = () => {
    const map = new Map<string, string>()
    return {
      getItem: (k: string) => map.get(k) ?? null,
      setItem: (k: string, v: string) => { map.set(k, v) },
      map,
    }
  }

  it('restores the position it wrote', () => {
    const s = store()
    writeSplit(0.44, s)
    expect(readSplit(s)).toBe(0.44)
  })

  it('clamps a stored value that is out of range', () => {
    const s = store()
    s.setItem('cnstruct.classicSplit', '0.99')
    expect(readSplit(s)).toBe(SPLIT_MAX)
  })

  it('defaults when nothing is stored or storage is unusable', () => {
    expect(readSplit(store())).toBe(SPLIT_DEFAULT)
    expect(readSplit(undefined)).toBe(SPLIT_DEFAULT)
    expect(readSplit({ getItem: () => { throw new Error('denied') } })).toBe(SPLIT_DEFAULT)
    expect(() => writeSplit(0.5, { setItem: () => { throw new Error('denied') } })).not.toThrow()
  })

  it('ignores a non-numeric stored value', () => {
    const s = store()
    s.setItem('cnstruct.classicSplit', 'wide')
    expect(readSplit(s)).toBe(SPLIT_DEFAULT)
  })
})

describe('compactTerm', () => {
  it('drops the unit the label carries', () => {
    expect(compactTerm('Wall Thickness (in)')).toBe('Wall Thickness')
    expect(compactTerm('Slab Length (ft)')).toBe('Slab Length')
  })

  it('prefers the drawing symbol when the label declares one', () => {
    expect(compactTerm('X -- Exterior Width (ft)')).toBe('X')
    expect(compactTerm('D1 — Inlet Diameter (in)')).toBe('D1')
    expect(compactTerm('C — Lateral Offset (in)')).toBe('C')
  })

  it('treats a long prefix as prose, not a symbol', () => {
    expect(compactTerm('Slab Length (ft)  — long side')).toBe('Slab Length')
    expect(compactTerm('Mats (single / double T&B)')).toBe('Mats')
  })

  it('leaves a bracket in the middle alone', () => {
    expect(compactTerm('X (exterior) width')).toBe('X (exterior) width')
  })
})

describe('displayValue', () => {
  it('normalises whatever was typed into a feet-inches field', () => {
    const f = field({ name: 'x', label: 'Span (ft)', dtype: 'float', is_feet_inches: true })
    for (const typed of ['5.5', '5-6', `5'-6"`, `5'6`]) {
      expect(displayValue(f, typed)).toBe(`5'-6"`)
    }
  })

  it('marks inches and whole feet from the label unit', () => {
    expect(displayValue(field({ name: 't', label: 'Wall Thickness (in)', dtype: 'int' }), '9'))
      .toBe('9"')
    expect(displayValue(field({ name: 'c', label: 'Max Earth Cover (ft)', dtype: 'int' }), '10'))
      .toBe(`10'`)
  })

  it('uses the choice label a template supplies', () => {
    const f = field({
      name: 'case', label: 'Loading Case',
      choices: ['case_1'], choice_labels: { case_1: 'Case 1' },
    })
    expect(displayValue(f, 'case_1')).toBe('Case 1')
  })

  it('title-cases a bare code the form never had to show', () => {
    const f = field({ name: 'case', label: 'Loading Case', choices: ['case_1', 'case_2'] })
    expect(displayValue(f, 'case_1')).toBe('Case 1')
    expect(displayValue(field({ name: 'm', label: 'Mats', choices: ['single'] }), 'single'))
      .toBe('Single')
    // Values that already read as text are left exactly as the template wrote them.
    expect(displayValue(field({ name: 's', label: 'Bar Size', choices: ['#5'] }), '#5')).toBe('#5')
    expect(displayValue(field({ name: 'g', label: 'Grate Type', choices: ['Type 24'] }), 'Type 24'))
      .toBe('Type 24')
  })

  it('passes unrecognised text through rather than mangling it', () => {
    expect(displayValue(field({ name: 'n', label: 'Note' }), 'per plan')).toBe('per plan')
    expect(displayValue(field({ name: 'n', label: 'Note' }), '  ')).toBe('')
  })
})

describe('formatChip', () => {
  const chip = (over: Partial<InputField> & { name: string }, v: FormValue) =>
    formatChip(field(over), v)

  it('reads a thickness off its part', () => {
    expect(chip({ name: 't', label: 'Wall Thickness (in)', dtype: 'int' }, '9')).toBe('9" Wall')
    expect(chip({ name: 't', label: 'Slab Thickness (in)', dtype: 'float' }, '8')).toBe('8" Slab')
  })

  it('counts in the noun the template used, singular when there is one', () => {
    expect(chip({ name: 'n', label: 'Number of Structures', dtype: 'int' }, '1'))
      .toBe('1 Structure')
    expect(chip({ name: 'n', label: 'Number of Structures', dtype: 'int' }, '3'))
      .toBe('3 Structures')
    expect(chip({ name: 'n', label: 'Number of Culverts', dtype: 'int' }, '2'))
      .toBe('2 Culverts')
  })

  it('does not stutter when the choice already repeats the term', () => {
    expect(chip({
      name: 'g', label: 'Grate Type',
      choices: ['Type 24', 'Type 18'],
    }, 'Type 24')).toBe('Type 24')
  })

  it('keeps the term when the value alone would mean nothing', () => {
    expect(chip({ name: 's', label: 'Bar Size', choices: ['#5'] }, '#5')).toBe('Bar Size #5')
    expect(chip({ name: 'c', label: 'Max Earth Cover (ft)', dtype: 'int', choices: ['10'] }, '10'))
      .toBe(`Max Earth Cover 10'`)
  })

  it('leads with the drawing symbol where the label gives one', () => {
    expect(chip({ name: 'd1', label: 'D1 — Inlet Diameter (in)', dtype: 'int' }, '36'))
      .toBe('D1 36"')
  })

  it('names a switch that is on and drops one that is off', () => {
    const mh = { name: 'm', label: 'Manhole', choices: ['yes', 'no'] }
    expect(chip(mh, 'yes')).toBe('Manhole')
    expect(chip(mh, 'no')).toBeNull()
    const bool = { name: 'b', label: 'Shear Key', dtype: 'bool' as const }
    expect(chip(bool, true)).toBe('Shear Key')
    expect(chip(bool, false)).toBeNull()
  })

  it('drops a dropdown parked on "none" rather than spending a slot on it', () => {
    expect(chip({
      name: 'sp', label: 'Side Pipe Diameter', choices: ['None', '18'],
    }, 'None')).toBeNull()
  })

  it('says nothing for a blank or missing value', () => {
    expect(chip({ name: 'y', label: 'Y -- Exterior Depth (ft)', is_feet_inches: true }, '')).toBeNull()
    expect(formatChip(field({ name: 'y', label: 'Y' }), undefined as never)).toBeNull()
  })
})

describe('summarizeInputs', () => {
  // The real G2 Inlet schema, labels and all.
  const g2 = [
    field({ name: 'x_dim_ft', label: 'X -- Exterior Width (ft)', dtype: 'float', is_feet_inches: true }),
    field({ name: 'wall_height_ft', label: 'Wall Height (ft)', dtype: 'float', is_feet_inches: true }),
    field({ name: 'y_dim_ft', label: 'Y -- Exterior Depth (ft)', dtype: 'float', is_feet_inches: true, advanced: true }),
    field({ name: 'wall_thick_in', label: 'Wall Thickness (in)', dtype: 'int' }),
    field({
      name: 'grate_type', label: 'Grate Type',
      choices: ['Type 24', 'Type 18'],
    }),
    field({ name: 'num_structures', label: 'Number of Structures', dtype: 'int' }),
  ]
  const g2Values: FormState = {
    x_dim_ft: `5'-6"`, wall_height_ft: `4'-0"`, y_dim_ft: `4'-6"`,
    wall_thick_in: '9', grate_type: 'Type 24', num_structures: '1',
  }

  it('reads like a detail-sheet header', () => {
    expect(summarizeInputs(g2, g2Values).map((c) => c.text)).toEqual([
      `5'-6" × 4'-6"`, 'Wall Height 4\'-0"', '9" Wall', 'Type 24', '1 Structure',
    ])
  })

  it('pairs the plan axes only when the template gave us both', () => {
    const oneAxis = summarizeInputs(g2, { ...g2Values, y_dim_ft: '' }).map((c) => c.text)
    // Y is derived on this template unless it is typed; show the axis we have
    // rather than inventing the other half.
    expect(oneAxis[0]).toBe(`X 5'-6"`)
    expect(oneAxis.join(' ')).not.toContain('×')
  })

  it('caps the header so it stays one line', () => {
    expect(summarizeInputs(g2, g2Values, 3)).toHaveLength(3)
  })

  it('puts primary fields ahead of advanced ones', () => {
    const mixed = [
      field({ name: 'adv', label: 'Advanced Thing', advanced: true }),
      field({ name: 'main', label: 'Main Thing' }),
    ]
    expect(summarizeInputs(mixed, { adv: 'a', main: 'm' }, 5).map((c) => c.name))
      .toEqual(['main', 'adv'])
  })

  it('works off any template schema, with no field names of its own', () => {
    // Junction Structure.
    const junction = [
      field({ name: 'd1_in', label: 'D1 — Inlet Diameter (in)', dtype: 'int', choices: ['36'] }),
      field({ name: 'span_ft', label: 'Inside Span (ft)', dtype: 'float', is_feet_inches: true }),
      field({ name: 'has_manhole', label: 'Manhole', choices: ['yes', 'no'] }),
    ]
    expect(summarizeInputs(junction, { d1_in: '36', span_ft: '5', has_manhole: 'yes' })
      .map((c) => c.text)).toEqual(['D1 36"', `Inside Span 5'-0"`, 'Manhole'])

    // Flat Slab — mostly straight bars, no symbols anywhere.
    const slab = [
      field({ name: 'slab_length_ft', label: 'Slab Length (ft)  — long side', dtype: 'float', is_feet_inches: true }),
      field({ name: 'slab_thickness_in', label: 'Slab Thickness (in)', dtype: 'float' }),
      field({ name: 'bar_size', label: 'Bar Size', choices: ['#5'] }),
    ]
    expect(summarizeInputs(slab, { slab_length_ft: '10.167', slab_thickness_in: '8', bar_size: '#5' })
      .map((c) => c.text)).toEqual([`Slab Length 10'-2"`, '8" Slab', 'Bar Size #5'])
  })

  it('falls back to the plain term rather than inventing meaning', () => {
    const odd = [field({ name: 'q', label: 'Something Unusual' })]
    expect(summarizeInputs(odd, { q: 'per plan' })[0].text).toBe('Something Unusual per plan')
  })

  it('returns nothing at all rather than a row of blanks', () => {
    expect(summarizeInputs(g2, {})).toEqual([])
  })
})
