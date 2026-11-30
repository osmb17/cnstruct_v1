// Monoline icons for the Takeoff job frame.
import type { ReactNode } from 'react'

const svg = (children: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.4} strokeLinecap="round" strokeLinejoin="round">
    {children}
  </svg>
)

/** Monoline glyphs on PDF Studio's 24-unit grid, drawn like its ribbon icons. */
export const FRAME_ICONS = {
  // A drawing sheet with a folded corner.
  sheet: svg(<><path d="M6 2.5h8l4 4v15H6z" /><path d="M14 2.5v4h4" /><path d="M9 12h6M9 15h6M9 18h4" /></>),
  // Barlist rows, and the spark of the AI read.
  generate: svg(<><path d="M3.5 7h8M3.5 11h8M3.5 15h11M3.5 19h11" /><path d="M18 3l1.1 2.9L22 7l-2.9 1.1L18 11l-1.1-2.9L14 7l2.9-1.1z" /></>),
  // The barlist table.
  results: svg(<><rect x="3.5" y="4.5" width="17" height="15" /><path d="M3.5 9.5h17M3.5 14.5h17M9 4.5v15" /></>),
  // The drawing, with a pen: back to marking up.
  studio: svg(<><path d="M12 21.5H5.5v-19H13l4 4v4.5" /><path d="M13 2.5v4h4" /><path d="M14.5 21.5l.8-3.3 5.2-5.2 2.5 2.5-5.2 5.2z" /></>),
  refresh: svg(<><path d="M19.5 12A7.5 7.5 0 1 1 17.3 6.7" /><path d="M19.5 3.5v4h-4" /></>),
  // A magnifier over the sheet: the close-up.
  zoom: svg(<><circle cx="10.5" cy="10.5" r="6" /><path d="M15 15l5.5 5.5" /><path d="M10.5 8v5M8 10.5h5" /></>),
  // Corners pushed out / pulled in: full screen and back.
  full: svg(<><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></>),
  exitFull: svg(<><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" /></>),
  upload: svg(<><path d="M12 15.5v-11M8 8.5l4-4 4 4" /><path d="M4.5 14.5v5h15v-5" /></>),
}
