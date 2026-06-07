// "Ray" — the assistant mascot: an S6 rebar hoop (rectangular hoop + lap leg)
// wearing a hard hat, with a friendly face. Drawn as a self-contained avatar
// badge (white disc + grayscale art) so it reads on dark and light backgrounds.
//
// A user-supplied image (static/mascot/ray.*) overrides this via the `src` prop.

export default function MascotIcon({ size = 28, src }: { size?: number; src?: string | null }) {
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

      {/* hard hat */}
      <line x1="32" y1="13" x2="32" y2="24" stroke="#1a1a1a" strokeWidth="2" strokeLinecap="round" />
      <path d="M23 25 A9 9 0 0 1 41 25 Z" fill="#3a3a3a" stroke="#1a1a1a"
        strokeWidth="2" strokeLinejoin="round" />
      <rect x="18" y="24" width="28" height="4.5" rx="2.2" fill="#3a3a3a"
        stroke="#1a1a1a" strokeWidth="2" />

      {/* S6 hoop body (rectangular hoop) */}
      <rect x="15" y="29" width="34" height="21" rx="3" fill="#ffffff"
        stroke="#1a1a1a" strokeWidth="2.6" />
      {/* lap leg — extends just past the bottom (S6 signature) */}
      <line x1="42" y1="32" x2="42" y2="53" stroke="#1a1a1a" strokeWidth="2.6" strokeLinecap="round" />

      {/* face */}
      <circle cx="27" cy="38" r="2" fill="#1a1a1a" />
      <circle cx="36" cy="38" r="2" fill="#1a1a1a" />
      <path d="M26 43 Q31 47 36 43" fill="none" stroke="#1a1a1a"
        strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}
