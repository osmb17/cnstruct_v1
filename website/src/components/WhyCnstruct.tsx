const FEATURES = [
  {
    title: "Deterministic, not a guess",
    body: "The bar math is rules, not a model. The same inputs always produce the same barlist — so every number is auditable and repeatable, which is what fabrication demands.",
  },
  {
    title: "Built on the standard plans",
    body: "Each structure encodes its governing Caltrans standard-plan sheet — bend deductions, hook extensions, lap and spacing logic — as a tested rule set, not a spreadsheet someone forgot to update.",
  },
  {
    title: "Complete, fabrication-ready output",
    body: "Every bar comes with its mark, size, quantity, cut length, bend type, and leg dimensions — and exports straight to CSV, XML, Excel, or PDF for the shop.",
  },
  {
    title: "Runs on your desktop",
    body: "A native Mac and Windows app. It works offline, launches fast, and keeps your project data on your machine — no upload, no account required to run a barlist.",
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
            Detailing you can hand straight to the shop.
          </h2>
        </div>

        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="rounded-2xl border border-line bg-white p-7"
            >
              <h3 className="text-xl font-semibold text-ink">{f.title}</h3>
              <p className="mt-3 leading-relaxed text-muted">{f.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
