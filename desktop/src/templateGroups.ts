// Grouping for the template picker (Dane's structure, 8-16): inlets, headwalls
// and walls, culverts and so on, each as its own branch, with every "Top"
// template sitting directly under the structure it caps.
//
// Order here is the order on screen, inside a group as well as between groups.
// Anything registered in the engine but missing below still shows, under
// "Other" — a new template must never silently vanish from the picker.

export interface TemplateGroup {
  label: string
  items: string[]
}

export interface SelectorPath { family?: string; type?: string }

// Display hierarchy only: every leaf must also be available from the engine.
const G_TYPES: TemplateGroup[] = [
  { label: 'G1', items: ['G1 Inlet', 'G1 Inlet Top'] },
  { label: 'G2', items: ['G2 Inlet', 'G2 Inlet Top', 'G2 Expanded Inlet', 'G2 Expanded Inlet Top'] },
  { label: 'G3', items: ['G3 Inlet', 'G3 Inlet Top'] },
  { label: 'G4', items: ['G4 Inlet'] },
  { label: 'G5', items: ['G5 Inlet', 'G5 Inlet Top'] },
  { label: 'G6', items: ['G6 Inlet', 'G6 Inlet Top'] },
]

export function gInletTypes(names: string[]): TemplateGroup[] {
  const available = new Set(expandTemplates(names))
  return G_TYPES.map(type => ({ ...type, items: type.items.filter(name => available.has(name)) }))
    .filter(type => type.items.length > 0)
}

export function supportedSelectorPath(path: SelectorPath | undefined, names: string[]): SelectorPath | undefined {
  if (!path) return undefined
  if (!groupTemplates(expandTemplates(names)).some(group => group.label === path.family)) return {}
  // A third level exists only for a structure with more than one variation.
  if (path.family && familyStructures(path.family, names).some(s => s.key === path.type && s.items.length > 1)) return path
  return { family: path.family }
}

// Selector levels: category → structure → variation. Display only: every
// leaf is an existing registry/picker name, sent to the engine unchanged.
export interface SelectorStructure {
  key: string       // stable path key (cnType for the G family, e.g. "G2")
  label: string     // shown at level 2, e.g. "G2 Inlet"
  items: string[]   // picker names; more than one means a variation level
}

/** Level-2 structures of a category. Every inlet Top sits under the inlet
 *  it caps, the way G2 does (owner, 2026-11-23): pick "GT1 Inlet", then
 *  "GT1" or "GT1 Top". Everything else is one structure each. */
export function familyStructures(family: string, names: string[]): SelectorStructure[] {
  if (family === 'G Inlets') {
    return gInletTypes(names).map(type => ({ key: type.label, label: `${type.label} Inlet`, items: type.items }))
  }
  const group = groupTemplates(expandTemplates(names)).find(g => g.label === family)
  const out: SelectorStructure[] = []
  for (const name of group?.items ?? []) {
    const host = name.endsWith(' Inlet Top') ? out.find(s => s.key === name.slice(0, -' Top'.length)) : undefined
    if (host) host.items.push(name)
    else out.push({ key: name, label: name, items: [name] })
  }
  return out
}

// Short level-3 labels: "GT1 Inlet" -> "GT1", "GT1 Inlet Top" -> "GT1 Top",
// "G2 Expanded Inlet Top" -> "G2 Expanded Top".
export function variationLabel(name: string): string {
  return name.replace(/ Inlet( Top)?$/, (_m, top) => (top ? ' Top' : ''))
}

/** Where a picker name sits in the selector, for the "current" display. */
export function locateStructure(name: string, names: string[]):
  { family: string; structure: SelectorStructure } | undefined {
  for (const group of groupTemplates(expandTemplates(names))) {
    const structure = familyStructures(group.label, names).find(s => s.items.includes(name))
    if (structure) return { family: group.label, structure }
  }
  return undefined
}

// The G family is ONE engine template ("G Inlet") with an `inlet_type` field,
// but detailers ask for a G1 or a G5, not "a G inlet, type 5". So the picker
// lists each type and the type field rides along invisibly.
//
// The names below are the retired per-type templates, which the engine still
// resolves via TEMPLATE_ALIASES + TEMPLATE_ALIAS_SEEDS — so sending "G5 Inlet"
// already generates a G5 server-side, and saved jobs keep working both ways.
export interface TemplateVariant {
  base: string
  seed: Record<string, string>
}

export const TEMPLATE_VARIANTS: Record<string, TemplateVariant> = {
  'G1 Inlet': { base: 'G Inlet', seed: { inlet_type: 'G1' } },
  'G3 Inlet': { base: 'G Inlet', seed: { inlet_type: 'G3' } },
  'G4 Inlet': { base: 'G Inlet', seed: { inlet_type: 'G4' } },
  'G5 Inlet': { base: 'G Inlet', seed: { inlet_type: 'G5' } },
  'G6 Inlet': { base: 'G Inlet', seed: { inlet_type: 'G6' } },
}

/** The inputs a variant name implies, or null for an ordinary template. */
export function variantSeed(name: string): Record<string, string> | null {
  return TEMPLATE_VARIANTS[name]?.seed ?? null
}

/** Registry name to send/fetch for a picker entry (variants map to their base). */
export function baseTemplate(name: string): string {
  return TEMPLATE_VARIANTS[name]?.base ?? name
}

/**
 * Picker name for a stored run: a saved "G Inlet" job carries its type in the
 * inputs, so reopening it selects the matching per-type entry rather than
 * leaving the dropdown blank on a name that is no longer listed.
 */
export function variantNameFor(template: string, inputs: Record<string, unknown>): string {
  for (const [name, v] of Object.entries(TEMPLATE_VARIANTS)) {
    if (v.base !== template) continue
    if (Object.entries(v.seed).every(([k, val]) => String(inputs?.[k] ?? '') === val)) return name
  }
  // No stored type (a plan-search hit, say) — land on the first entry of the
  // family rather than on a base name the picker no longer lists.
  const first = Object.keys(TEMPLATE_VARIANTS).find((n) => TEMPLATE_VARIANTS[n].base === template)
  return first ?? template
}

/** Replace each merged base name with its per-type entries, in place. */
export function expandTemplates(names: string[]): string[] {
  const out: string[] = []
  for (const n of names) {
    const variants = Object.keys(TEMPLATE_VARIANTS).filter((v) => TEMPLATE_VARIANTS[v].base === n)
    if (variants.length) out.push(...variants)
    else out.push(n)
  }
  return out
}

const GROUPS: TemplateGroup[] = [
  {
    label: 'G Inlets',
    items: [
      'G1 Inlet',
      'G1 Inlet Top',
      'G2 Inlet',
      'G2 Inlet Top',
      'G2 Expanded Inlet',
      'G2 Expanded Inlet Top',
      'G3 Inlet',
      'G3 Inlet Top',
      'G4 Inlet',
      'G5 Inlet',
      'G5 Inlet Top',
      'G6 Inlet',
      'G6 Inlet Top',
    ],
  },
  {
    label: 'GT Inlets',
    items: [
      'GT1 Inlet', 'GT1 Inlet Top', 'GT2 Inlet', 'GT2 Inlet Top',
      'GT3 Inlet', 'GT3 Inlet Top', 'GT4 Inlet', 'GT4 Inlet Top',
    ],
  },
  {
    label: 'O Inlets',
    items: [
      'OS Inlet', 'OS Inlet Top', 'OL Inlet', 'OL Inlet Top', 'GO Inlet',
      'GO Inlet Top', 'GDO Inlet', 'GDO Inlet Top', 'GOL Inlet', 'GOL Inlet Top',
    ],
  },
  {
    label: 'Headwalls & Walls',
    items: [
      'Straight Headwall',
      'L Headwall',
      'Retaining Wall Type 1',
      'Box Culvert Wingwall',
    ],
  },
  {
    label: 'Culverts',
    items: ['Box Culvert', 'Double Box Culvert'],
  },
  {
    label: 'Junction & Pipe',
    items: [
      'Junction Structure',
      'Concrete Pipe Collar',
      'Pipe Encasement',
      'Catch Basin (Draft)',
    ],
  },
  {
    label: 'Slabs & Cages',
    items: ['Flat Slab', 'Slab on Grade', 'Circular Cage', 'Rectangular Cage'],
  },
]

/** Bucket the registry's template names into display groups. */
export function groupTemplates(names: string[]): TemplateGroup[] {
  const available = new Set(names)
  const placed = new Set<string>()

  const out: TemplateGroup[] = []
  for (const g of GROUPS) {
    const items = g.items.filter((n) => available.has(n))
    items.forEach((n) => placed.add(n))
    if (items.length) out.push({ label: g.label, items })
  }

  // Registry order for the leftovers, so a newly added template lands at the
  // bottom rather than disappearing until someone updates this file.
  const rest = names.filter((n) => !placed.has(n))
  if (rest.length) out.push({ label: 'Other', items: rest })

  return out
}
