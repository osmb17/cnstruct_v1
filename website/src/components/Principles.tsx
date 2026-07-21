const PRINCIPLES = [
  {
    number: "01",
    title: "Precise",
    body: "Produce fabrication-ready barlists and shop drawings driven by structured engineering rules.",
  },
  {
    number: "02",
    title: "Educational",
    body: "The software doesn't simply produce barlists: it develops users into knowledgeable Caltrans rebar detailers by explaining the reasoning behind every reinforcement decision.",
  },
  {
    number: "03",
    title: "Accessible",
    body: "Enable contractors, estimators, and new detailers to create professional rebar details without prior detailing experience.",
  },
];

export default function Principles() {
  return (
    <section className="border-t border-line bg-bg">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="reveal max-w-2xl">
          <span className="font-mono text-xs uppercase tracking-widest text-faint">
            Principles
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
            What CNSTRUCT is built on.
          </h2>
        </div>

        <div className="reveal mt-14 grid gap-6 md:grid-cols-3">
          {PRINCIPLES.map(({ number, title, body }) => (
            <div key={title} className="rounded-2xl border border-line bg-white p-7">
              <span className="font-mono text-xs tracking-widest text-faint">
                {number}
              </span>
              <h3 className="mt-4 text-lg font-semibold text-ink">{title}</h3>
              <p className="mt-2.5 text-[0.95rem] leading-relaxed text-muted">
                {body}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
