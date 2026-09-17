/** Exact input-contract equality, independent of object key insertion order.
 * A mismatch invalidates the result; there is no attempt to migrate row edits.
 */
export function sameClassicInputs(a: Record<string, unknown>, b: Record<string, unknown>): boolean {
  const canonical = (v: unknown): string => {
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      return JSON.stringify(Object.keys(v).sort().map((k) => [k, canonical((v as Record<string, unknown>)[k])]))
    }
    return JSON.stringify(v)
  }
  return canonical(a) === canonical(b)
}
