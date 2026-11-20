// Which restricted tools the header launcher offers to this person.
// One rule, tested on its own: a tool is listed only for people allowed to
// open it. The servers enforce the same rule again on every request, so this
// decides what is shown, not what is permitted.
import type { ToolLauncher } from '../components/ModeSwitch'
import { TOOL_NAMES } from './toolNames'

export function toolLaunchers(who: { isAdmin: boolean; isPhone: boolean }, open: { frontDesk: () => void },
  active: { frontDesk?: boolean } = {}): ToolLauncher[] {
  // Phones keep a one-row bar: staff tools stay in the account menu there.
  if (!who.isAdmin || who.isPhone) return []
  return [{
    id: 'front-desk', label: TOOL_NAMES.frontDesk, onOpen: open.frontDesk,
    title: 'Front Desk: quote requests and orders from email', active: !!active.frontDesk,
  }]
  // Bar Entry is added here, for staff, once its pilot is released.
}
