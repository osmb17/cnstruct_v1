import type { AppMode } from '../components/ModeSwitch'
import type { SelectorPath } from '../templateGroups'

export interface WorkspaceRoute {
  mode: AppMode
  template: string
  selector?: SelectorPath
}

const modes: AppMode[] = ['classic', 'pro', 'cuts']
export function readWorkspaceRoute(url: URL, fallback: AppMode = 'classic'): WorkspaceRoute {
  const mode = url.searchParams.get('cnMode')
  const route: WorkspaceRoute = {
    mode: modes.includes(mode as AppMode) ? mode as AppMode : fallback,
    template: url.searchParams.get('cnTemplate') ?? '',
  }
  if (url.searchParams.get('cnSelect') === '1') {
    route.selector = {}
    const family = url.searchParams.get('cnFamily')
    const type = url.searchParams.get('cnType')
    if (family) route.selector.family = family
    if (family && type) route.selector.type = type
  }
  return route
}

export function writeWorkspaceRoute(route: WorkspaceRoute, action: 'push' | 'replace') {
  // Public entry points belong to main.tsx, never to workspace navigation.
  if (/^\/(order|ar)\//.test(window.location.pathname)) return
  const url = new URL(window.location.href)
  url.searchParams.set('cnMode', route.mode)
  if (route.template) url.searchParams.set('cnTemplate', route.template)
  else url.searchParams.delete('cnTemplate')
  for (const key of ['cnSelect', 'cnFamily', 'cnType']) url.searchParams.delete(key)
  if (route.selector) {
    url.searchParams.set('cnSelect', '1')
    if (route.selector.family) url.searchParams.set('cnFamily', route.selector.family)
    if (route.selector.type) url.searchParams.set('cnType', route.selector.type)
  }
  const target = url.pathname + url.search + url.hash
  const state = { ...window.history.state, cnstruct: { version: 1, ...route } }
  if (action === 'push' && target !== window.location.pathname + window.location.search + window.location.hash) {
    window.history.pushState(state, '', target)
  } else if (action === 'replace') {
    window.history.replaceState(state, '', target)
  }
}
