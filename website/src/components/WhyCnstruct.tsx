const FEATURES: { title: string; paragraphs: string[] }[] = [
  {
    title: "Seconds, Not Hours",
    paragraphs: [
      "Enter your structure dimensions and generate a complete barlist and shop drawing in seconds. CNSTRUCT automates the manual calculations, allowing detailers to spend more time reviewing the final output instead of building every bar from scratch.",
    ],
  },
  {
    title: "Built on Standard Plans",
    paragraphs: [
      "Each structure follows the applicable Caltrans standard plans, tables, and detailing requirements. CNSTRUCT applies the required calculations for bar dimensions, spacing, lap lengths, and bend requirements through a consistent standards-based engine.",
    ],
  },
  {
    title: "Complete Fabrication-Ready Output",
    paragraphs: [
      "Generate detailed barlists and shop drawings with bar marks, sizes, quantities, cut lengths, bend types, and leg dimensions. Export your completed details into the formats your team needs for fabrication and review.",
    ],
  },
  {
    title: "Built by People Who Detail, Fabricate, and Place Rebar",
    paragraphs: [
      "CNSTRUCT was developed from 57 years of real-world reinforcing steel experience at Vista Steel. Our standards-based engine is built from decades of detailing, fabrication, and field installation knowledge, ensuring the output is not only calculated correctly, but practical to fabricate and place.",
      "Every barlist is created with an understanding of how reinforcing steel moves from the drawing, to the shop, to the jobsite. CNSTRUCT combines Caltrans standards with hands-on industry experience to generate rebar details that work in the real world.",
    ],
  },
];

export default function WhyCnstruct() {
  return (
    <section id="why" className="border-t border-line bg-bg-alt">
      <div className="reveal mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="max-w-2xl">
          <span className="font-mono text-xs uppercase tracking-widest text-faint">
            Why CNSTRUCT
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
            Caltrans rebar detailing, ready for fabrication.
          </h2>
        </div>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="rounded-2xl border border-line bg-white p-7"
            >
              <h3 className="text-xl font-semibold text-ink">{f.title}</h3>
              {f.paragraphs.map((p) => (
                <p key={p.slice(0, 24)} className="mt-3 leading-relaxed text-muted">
                  {p}
                </p>
              ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
