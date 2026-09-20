// Local concurrency metadata only; never serialized with tags or drafts.
export class RereadOwnership {
  private revision = 0
  private edits = new Map<number, Map<string, number>>()
  private activeRow: number | null = null

  edit(row: number, field: string) {
    const fields = this.edits.get(row) ?? new Map<string, number>()
    fields.set(field, (fields.get(field) ?? 0) + 1)
    this.edits.set(row, fields)
  }

  begin(row: number) {
    const revision = ++this.revision
    this.activeRow = row
    const snapshot = new Map(this.edits.get(row))
    const current = () => revision === this.revision
    return {
      current,
      canWrite: (field: string) => current()
        && (snapshot.get(field) ?? 0) === (this.edits.get(row)?.get(field) ?? 0),
    }
  }

  remove(row: number) {
    if (this.activeRow === row) this.reset()
    this.edits.delete(row)
  }

  reset() {
    this.revision += 1
    this.activeRow = null
    this.edits.clear()
  }
}
