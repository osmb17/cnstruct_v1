import { EXPORT_FORMATS } from "@/lib/site";

const STEPS = [
  {
    n: "01",
    title: "Enter the geometry",
    body: "Pick a structure type and enter the dimensions you already have — pipe diameter, wall height, span, cover, slab thickness. Sensible defaults and live diagrams keep input fast.",
  },
  {
    n: "02",
    title: "The engine applies the standard plan",
    body: "CNSTRUCT runs the governing Caltrans standard-plan formulas as deterministic rules — bend deductions, hook extensions, lap and spacing logic — to size and count every bar.",
  },
  {
    n: "03",
    title: "Export a fabrication-ready barlist",
    body: `Get a complete barlist with marks, sizes, quantities, cut lengths, bend types, and leg dimensions — ready to export to ${EXPORT_FORMATS.join(", ")}.`,
  },
];

export default function HowItWorks() {
  return (
    <section id="how" className="border-t border-line bg-bg-alt">
      <div className="reveal mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="max-w-2xl">
          <span className="font-mono text-xs uppercase tracking-widest text-faint">
            How it works
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
            Hours of manual takeoff, replaced by three steps.
          </h2>
          <p className="mt-4 text-lg text-muted">
            Rebar detailing is repetitive, formula-driven, and unforgiving of
            arithmetic slips. CNSTRUCT does the bar math the same way every time.
          </p>
        </div>

        <div className="mt-14 grid gap-6 md:grid-cols-3">
          {STEPS.map((s) => (
            <div
              key={s.n}
              className="relative rounded-2xl border border-line bg-white p-7"
            >
              <span className="font-mono text-sm font-semibold text-faint">
                {s.n}
              </span>
              <h3 className="mt-4 text-xl font-semibold text-ink">{s.title}</h3>
              <p className="mt-3 text-[0.95rem] leading-relaxed text-muted">
                {s.body}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
