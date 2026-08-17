import { EXPORT_FORMATS } from "@/lib/site";

/**
 * A representative barlist row (illustrative — mirrors the app's columns).
 * Marks follow the engine convention: bar size drives the hundreds digit
 * (#4 → 400-series, #5 → 500-series), numbered in list order. Straight bars
 * carry no mark, same as calculator._apply_numeric_marks().
 */
const ROWS = [
  { mark: "500", size: "#5", qty: 18, len: "6'-7\"", bend: "2", a: "60\"", b: "12\"", d: "" },
  { mark: "501", size: "#5", qty: 24, len: "8'-9\"", bend: "11", a: "80\"", b: "12\"", d: "14\"" },
  { mark: "", size: "#5", qty: 14, len: "9'-4\"", bend: "Str", a: "", b: "", d: "" },
  { mark: "400", size: "#4", qty: 12, len: "4'-2\"", bend: "2", a: "38\"", b: "9\"", d: "" },
  { mark: "502", size: "#5", qty: 16, len: "5'-1\"", bend: "11", a: "44\"", b: "12\"", d: "14\"" },
  { mark: "503", size: "#5", qty: 8, len: "7'-0\"", bend: "2", a: "66\"", b: "12\"", d: "" },
];

function HeadwallDiagram() {
  return (
    <svg viewBox="0 0 300 230" className="h-full w-full" role="img" aria-label="Headwall elevation diagram">
      {/* concrete wall */}
      <rect x="40" y="36" width="220" height="150" fill="#f0f0ef" stroke="#1a1a1a" strokeWidth="2" />
      {/* ground line */}
      <line x1="12" y1="186" x2="288" y2="186" stroke="#1a1a1a" strokeWidth="2" />
      <path d="M20 192 L28 186 M34 192 L42 186 M48 192 L56 186 M62 192 L70 186" stroke="#9a9a9a" strokeWidth="1.4" />
      {/* pipe opening */}
      <circle cx="150" cy="120" r="34" fill="#ffffff" stroke="#1a1a1a" strokeWidth="2" />
      <circle cx="150" cy="120" r="27" fill="none" stroke="#777" strokeWidth="1" strokeDasharray="3 3" />
      {/* vertical rebar (VW) */}
      {[60, 84, 108, 192, 216, 240].map((x) => (
        <line key={x} x1={x} y1="42" x2={x} y2="180" stroke="#555" strokeWidth="1.5" strokeDasharray="5 4" />
      ))}
      {/* horizontal rebar (WH) */}
      {[60, 84, 156, 176].map((y) => (
        <line key={y} x1="46" y1={y} x2="254" y2={y} stroke="#999" strokeWidth="1.2" strokeDasharray="5 4" />
      ))}
      {/* dimension: H */}
      <line x1="24" y1="36" x2="24" y2="186" stroke="#1a1a1a" strokeWidth="1" />
      <text x="16" y="115" fontSize="11" fill="#1a1a1a" fontFamily="monospace" transform="rotate(-90 16 115)">H</text>
      {/* label T */}
      <text x="150" y="28" fontSize="10" fill="#1a1a1a" fontFamily="monospace" textAnchor="middle">D89A · ELEVATION</text>
    </svg>
  );
}

export default function ProductShowcase() {
  return (
    <section
      id="product"
      className="relative z-10 mx-auto -mt-12 max-w-6xl px-5 pb-12 sm:-mt-20 sm:px-8"
    >
      <div className="animate-rise overflow-hidden rounded-2xl border border-line-strong bg-white shadow-[0_30px_70px_-32px_rgba(0,0,0,0.40)]">
        {/* window chrome */}
        <div className="flex items-center gap-2 border-b border-line bg-bg-alt px-4 py-3">
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="ml-3 font-mono text-xs text-muted">
            CNSTRUCT · Rebar Detail Generator
          </span>
          <span className="ml-auto hidden items-center gap-1.5 sm:flex">
            {EXPORT_FORMATS.map((f) => (
              <span key={f} className="rounded border border-line px-2 py-0.5 font-mono text-[0.65rem] text-muted">
                {f}
              </span>
            ))}
          </span>
        </div>

        {/* body */}
        <div className="grid grid-cols-1 lg:grid-cols-[300px_1fr]">
          {/* left: structure + inputs */}
          <div className="border-b border-line p-5 lg:border-b-0 lg:border-r">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-semibold text-ink">Headwall</span>
              <span className="rounded bg-ink px-2 py-0.5 font-mono text-[0.65rem] text-white">
                D89A / D89B
              </span>
            </div>
            <div className="aspect-[4/3] w-full rounded-lg border border-line bg-white p-2">
              <HeadwallDiagram />
            </div>
            <dl className="mt-4 space-y-2 font-mono text-xs">
              {[
                ["Pipe Ø", "36 in"],
                ["Wall height H", "5'-0\""],
                ["Wall thickness T", "10 in"],
                ["Earth cover", "10 ft"],
              ].map(([k, v]) => (
                <div key={k} className="flex items-center justify-between border-b border-line-soft pb-1.5">
                  <dt className="text-muted">{k}</dt>
                  <dd className="text-ink">{v}</dd>
                </div>
              ))}
            </dl>
          </div>

          {/* right: barlist */}
          <div className="overflow-x-auto p-5">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-semibold text-ink">Barlist</span>
              <span className="font-mono text-xs text-muted">{ROWS.filter((r) => r.mark).length} marks · 92 bars</span>
            </div>
            <table className="w-full border-collapse text-left font-mono text-xs">
              <thead>
                <tr className="border-b border-line-strong text-muted">
                  {["Mark", "Size", "Qty", "Length", "Bend", "A", "B", "D"].map((h) => (
                    <th key={h} className="px-2 py-2 font-medium">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ROWS.map((r, i) => (
                  <tr key={r.mark || `str-${i}`} className="border-b border-line-soft text-ink">
                    <td className="px-2 py-2 font-semibold">{r.mark}</td>
                    <td className="px-2 py-2">{r.size}</td>
                    <td className="px-2 py-2">{r.qty}</td>
                    <td className="px-2 py-2">{r.len}</td>
                    <td className="px-2 py-2">{r.bend}</td>
                    <td className="px-2 py-2 text-muted">{r.a}</td>
                    <td className="px-2 py-2 text-muted">{r.b}</td>
                    <td className="px-2 py-2 text-muted">{r.d}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 font-mono text-[0.7rem] text-faint">
              Representative output. Every bar is calculated to the governing
              Caltrans standard plan, ready for fabrication and review.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
