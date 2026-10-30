import { createContext } from 'react'

// Portals live outside the hidden workspace DOM but share its React context.
export const WorkspaceVisible = createContext(true)
