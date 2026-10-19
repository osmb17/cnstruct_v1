import { useEffect, useState } from 'react'
import { listJobInstances } from '../api'
import type { JobInstance } from '../api'

// Shown when Generate could not be saved because the job already holds
// several saved structures of this template and the workspace is not tied to
// one of them. The detailer picks: open one of the existing instances, or
// save what is on screen as a new instance. Nothing is written until they do.

interface Props {
  template: string
  project: string
  jobNumber: string
  busy: boolean
  onOpen: (runId: number) => void
  onSaveAsNew: (fromRunId: number) => void
  onDismiss: () => void
}

export default function InstanceChoice({ template, project, jobNumber, busy, onOpen, onSaveAsNew, onDismiss }: Props) {
  const [instances, setInstances] = useState<JobInstance[] | null>(null)
  const [failed, setFailed] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    listJobInstances(project, jobNumber)
      .then((all) => {
        if (!live) return
        const same = all.filter(i => i.template === template)
        setInstances(same.length ? same : all)
      })
      .catch((e) => { if (live) setFailed((e as Error).message) })
    return () => { live = false }
  }, [template, project, jobNumber])

  const job = [project, jobNumber && `Job #${jobNumber}`].filter(Boolean).join(' · ')
  return (
    <div className="alert instance-choice" role="alert" data-testid="instance-choice">
      <p>
        <strong>Not saved yet.</strong> {job} already has more than one saved {template}. Choose which one this
        is, so the save cannot land on the wrong structure:
      </p>
      {failed && <p>Could not list them: {failed}</p>}
      {instances && (
        <ul className="instance-choice-list">
          {instances.map(i => (
            <li key={i.run_id}>
              <button className="btn-open" disabled={busy} onClick={() => onOpen(i.run_id)}>
                Open {i.structure_label || `${i.template} · instance ${i.run_id}`}
              </button>
              <span className="dim"> {i.eligible ? 'approved' : 'not approved'} · saved {i.created_at}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="dim">Opening one shows its saved inputs; what is on screen now is kept as a draft.</p>
      <div className="instance-choice-actions">
        <button className="btn-open" disabled={busy || !instances?.length}
          onClick={() => instances?.length && onSaveAsNew(instances[0].run_id)}>
          {busy ? 'Saving…' : 'Save as a new instance'}
        </button>
        <button className="btn-open" disabled={busy} onClick={onDismiss}>Not now</button>
      </div>
    </div>
  )
}
