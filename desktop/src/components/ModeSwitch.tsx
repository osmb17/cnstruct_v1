export type AppMode = 'classic' | 'pro'

interface Props {
  mode: AppMode
  onChange: (mode: AppMode) => void
}

// Segmented pill toggle in the header: switches between the manual-input
// engine ("Cnstruct") and the upload-a-PDF pipeline ("CnstructPRO").
export default function ModeSwitch({ mode, onChange }: Props) {
  return (
    <div className="mode-switch" role="tablist" aria-label="Application mode">
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'classic'}
        className={`mode-switch-btn${mode === 'classic' ? ' is-active' : ''}`}
        onClick={() => onChange('classic')}
      >
        Cnstruct
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'pro'}
        className={`mode-switch-btn${mode === 'pro' ? ' is-active' : ''}`}
        onClick={() => onChange('pro')}
      >
        PRO
      </button>
    </div>
  )
}
