import { PRO_SONNET_TEST_MODEL } from '../proApi'

const LABELS: Record<string, string> = {
  'claude-opus-5-5': 'Claude Opus 5.5',
  'claude-sonnet-4-5-20250929': 'Claude Sonnet 4.5',
}

/**
 * Which model the NEXT upload will be extracted with, shown before a PDF is
 * chosen. Opus 5.5 is the default; Sonnet appears only under the explicit
 * ?pro_model=sonnet testing override, and then says so loudly.
 */
export default function ProModelNotice({ model }: { model: string }) {
  const label = LABELS[model] ?? model
  if (model === PRO_SONNET_TEST_MODEL) {
    return (
      <div className="alert warn" role="status" data-testid="pro-upload-model">
        Testing override: new uploads use <strong>{label}</strong>, not the default Claude Opus 5.5.
        Open <span className="mono">?pro_model=default</span> to switch back.
      </div>
    )
  }
  return (
    <div className="pro-drop-sub mono" data-testid="pro-upload-model">
      Extraction model: <strong>{label}</strong>
    </div>
  )
}
