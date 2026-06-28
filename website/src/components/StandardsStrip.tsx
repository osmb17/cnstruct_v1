const SHEETS = [
  "D80",
  "D81",
  "D84",
  "D85",
  "D89A",
  "D89B",
  "D91A",
  "D91B",
  "D73A",
  "D74",
  "D75",
];

export default function StandardsStrip() {
  // Two copies back-to-back so the -50% marquee loop is seamless.
  const row = [...SHEETS, ...SHEETS];
  return (
    <section className="border-y border-line bg-white">
      <div className="mx-auto max-w-6xl px-5 py-9 sm:px-8">
        <p className="text-center font-mono text-xs uppercase tracking-widest text-faint">
          Implements the Caltrans Standard Plans
        </p>
        <div className="marquee-fade mt-6 overflow-hidden" aria-hidden="true">
          <div className="animate-marquee flex gap-3">
            {row.map((s, i) => (
              <span
                key={`${s}-${i}`}
                className="inline-flex shrink-0 items-center rounded-md border border-line bg-bg px-4 py-2 font-mono text-sm text-muted"
              >
                {s}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
