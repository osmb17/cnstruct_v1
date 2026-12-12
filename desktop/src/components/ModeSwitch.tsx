// The CNSTRUCT tool launcher in the header: one strip, one visual language.
//
// Product names are defined here and nowhere else. They are what people see;
// the ids ('classic', 'pro', 'cuts') are internal and stay as they are in
// URLs, saved drafts and the API.
import { TOOL_NAMES } from '../lib/toolNames'

export type AppMode = 'classic' | 'pro' | 'cuts'

/** A tool that opens over the workspace instead of switching it (Front Desk,
 *  and Bar Entry once its pilot is released). The caller decides who
 *  sees it: pass a launcher only to people allowed to open that tool. */
export interface ToolLauncher {
  id: string; label: string; short?: string; title: string; onOpen: () => void; active?: boolean
  /** Something about this tool needs attention: a red dot, and the words as its title. */
  alert?: string
}

interface Props {
  mode: AppMode
  onChange: (mode: AppMode) => void
  launchers?: ToolLauncher[]
}

const TABS: { id: AppMode; label: string; short?: string; title: string }[] = [
  { id: 'classic', label: TOOL_NAMES.classic, title: 'Standards: pick a standard-plan structure and get its barlist' },
  { id: 'pro', label: TOOL_NAMES.pro, title: 'Takeoff: upload structural drawings and review the extracted barlist' },
  { id: 'cuts', label: TOOL_NAMES.cuts, title: "CUT: turn fabrication tags into a cutting plan from 60' stock" },
]

const Label = ({ label, short }: { label: string; short?: string }) => (short ? (
  <><span className="tool-full">{label}</span><span className="tool-short" aria-hidden="true">{short}</span></>
) : <>{label}</>)

export default function ModeSwitch({ mode, onChange, launchers = [] }: Props) {
  // A launcher that is open owns the highlight: two lit tabs would say two
  // tools are on screen.
  const launched = launchers.some((l) => l.active)
  return (
    <nav className="mode-switch" aria-label="CNSTRUCT tools">
      <div role="tablist" aria-label="Application mode" className="mode-switch-tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={mode === t.id}
            aria-label={t.label}
            title={t.title}
            className={`mode-switch-btn${mode === t.id && !launched ? ' is-active' : ''}`}
            onClick={() => onChange(t.id)}
          >
            <Label label={t.label} short={t.short} />
          </button>
        ))}
      </div>
      {launchers.map((l) => (
        <button key={l.id} type="button" aria-label={l.alert ? `${l.label}: ${l.alert}` : l.label}
          title={l.alert ?? l.title}
          aria-pressed={l.active ? true : undefined}
          className={`mode-switch-btn mode-switch-launch${l.active ? ' is-active' : ''}`} onClick={l.onOpen}>
          <Label label={l.label} short={l.short} />
          {l.alert && <span className="mode-switch-alert" aria-hidden="true" />}
        </button>
      ))}
    </nav>
  )
}
