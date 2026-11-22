// Which restricted tools the header launcher offers to this person.
// One rule, tested on its own: a tool is listed only for people allowed to
// open it. The servers enforce the same rule again on every request, so this
// decides what is shown, not what is permitted.
import type { ToolLauncher } from '../components/ModeSwitch'
import { TOOL_NAMES } from './toolNames'

export function toolLaunchers(who: { isAdmin: boolean; isPhone: boolean },
  open: { frontDesk: () => void; barEntry?: () => void },
  active: { frontDesk?: boolean; barEntry?: boolean } = {}): ToolLauncher[] {
  // Phones keep a one-row bar: staff tools stay in the account menu there.
  if (!who.isAdmin || who.isPhone) return []
  const tools: ToolLauncher[] = [{
    id: 'front-desk', label: TOOL_NAMES.frontDesk, onOpen: open.frontDesk,
    title: 'Front Desk: quote requests and orders from email', active: !!active.frontDesk,
  }]
  // Bar Entry: staff only, a tab of its own since 2026-11-22 (owner: the
  // inputter belongs with the tools, not behind a header icon).
  if (open.barEntry) {
    tools.push({
      id: 'bar-entry', label: TOOL_NAMES.inputter, onOpen: open.barEntry,
      title: 'Bar Entry: type bars, get a barlist', active: !!active.barEntry,
    })
  }
  return tools
}
