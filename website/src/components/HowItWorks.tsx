const STEPS = [
  {
    n: "01",
    title: "Select Your Structure",
    body: "Choose the Caltrans standard structure you need to build. CNSTRUCT follows the applicable standard plans, tables, and detailing requirements specific to that structure.",
  },
  {
    n: "02",
    title: "Enter Your Project Dimensions",
    body: "Input the field conditions unique to your project: heights, spans, wall thicknesses, openings, clearances, and other required parameters. CNSTRUCT guides your inputs with built-in checks, notes, and standard requirements.",
  },
  {
    n: "03",
    title: "Generate Your Barlist & Shop Drawing",
    body: "CNSTRUCT applies Caltrans detailing rules to calculate bar sizes, quantities, cut lengths, bends, and dimensions. If a design condition falls outside standard requirements, CNSTRUCT identifies the issue, explains the conflict, and helps you continue with the correct information.",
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
            Hours of manual detailing, simplified into three steps.
          </h2>
          <p className="mt-4 text-lg text-muted">
            Caltrans structures follow defined standards, tables, and formulas,
            but every project has unique field conditions. CNSTRUCT combines
            standard-plan requirements with your project dimensions to generate
            accurate barlists and shop drawings while checking for compliance
            along the way.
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
