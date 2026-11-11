// Every dimension letter a BarRow can carry, in bend-chart order. Kept next to
// the bend detail because the barlist table only has columns for a subset
// (A–D, G, plus H/J/K/O when used) — E, F and R exist on the bar but have no
// column, so the expanded row is the only place they can surface.
export const LEG_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'J', 'K', 'O', 'R'] as const
