// "Ray" — a friendly anthropomorphized rebar for the Rebar Detailing Assistant.
// A ribbed (deformed) bar body with a hooked top and a little face. Drawn as a
// self-contained avatar badge (white disc + grayscale art) so it reads on both
// the dark Ask-Ray button and light backgrounds.

export default function MascotIcon({ size = 28, src }: { size?: number; src?: string | null }) {
  // User-supplied avatar (static/mascot/ray.*) takes precedence; rendered as a
  // round avatar. Falls back to the built-in rebar drawing below.
  if (src) {
    return (
      <img
        src={src}
        width={size}
        height={size}
        alt="Ray"
        style={{ display: 'block', width: size, height: size, borderRadius: '50%', objectFit: 'cover' }}
      />
    )
  }
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      {/* avatar disc */}
      <circle cx="32" cy="32" r="31" fill="#ffffff" stroke="#1a1a1a" strokeWidth="2" />

      {/* hooked top of the bar (the standard rebar hook = his "sprout") */}
      <path d="M32 20 C32 11 44 10 43 19" fill="none" stroke="#1a1a1a"
        strokeWidth="3.2" strokeLinecap="round" />

      {/* bar body (ribbed deformed bar) */}
      <rect x="24" y="19" width="16" height="33" rx="8" fill="#d4d4d4"
        stroke="#1a1a1a" strokeWidth="2" />

      {/* deformation ribs on the lower body */}
      <line x1="25" y1="43" x2="39" y2="40.5" stroke="#1a1a1a" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="25" y1="48" x2="39" y2="45.5" stroke="#1a1a1a" strokeWidth="1.8" strokeLinecap="round" />

      {/* face */}
      <circle cx="29" cy="30" r="1.8" fill="#1a1a1a" />
      <circle cx="37" cy="30" r="1.8" fill="#1a1a1a" />
      <path d="M28 35 Q32 39 36 35" fill="none" stroke="#1a1a1a"
        strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}
