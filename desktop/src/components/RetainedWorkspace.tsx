import { useState, type ReactNode } from 'react'
import { WorkspaceVisible } from '../lib/workspaceVisibility'

// Keep local editors mounted with their last props while another Classic
// workspace owns App's active state. No engineering data is cloned here.
export default function RetainedWorkspace({ current, visible, children }: {
  current: boolean
  visible: boolean
  children: ReactNode
}) {
  const [content, setContent] = useState(children)
  if (current && content !== children) setContent(children)
  return (
    <WorkspaceVisible value={visible}>
      <div hidden={!visible} style={{ display: visible ? 'contents' : 'none' }}>
        {current ? children : content}
      </div>
    </WorkspaceVisible>
  )
}
