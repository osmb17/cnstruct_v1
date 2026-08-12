export type AppMode = 'classic' | 'pro' | 'cuts'

interface Props {
  mode: AppMode
  onChange: (mode: AppMode) => void
}

const TABS: { id: AppMode; label: string; title: string }[] = [
  { id: 'classic', label: 'Classic', title: 'Manual input: generate a barlist from a structure' },
  { id: 'pro', label: 'PRO', title: 'Upload and extract from a bid PDF' },
  { id: 'cuts', label: 'Cut', title: "Enter fabrication tags and optimise them into 60' stock" },
]

// Segmented pill toggle in the header: the manual-input engine ("Classic"),
// the upload-a-PDF pipeline ("PRO"), and the standalone tag-to-cutting-plan
// optimizer ("Cut").
export default function ModeSwitch({ mode, onChange }: Props) {
  return (
    <div className="mode-switch" role="tablist" aria-label="Application mode">
      {TABS.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={mode === t.id}
          title={t.title}
          className={`mode-switch-btn${mode === t.id ? ' is-active' : ''}`}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}
