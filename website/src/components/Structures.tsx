import { STRUCTURES } from "@/lib/site";

export default function Structures() {
  return (
    <section id="structures" className="border-t border-line">
      <div className="reveal mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-end">
          <div className="max-w-2xl">
            <span className="font-mono text-xs uppercase tracking-widest text-faint">
              Coverage
            </span>
            <h2 className="mt-3 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
              {STRUCTURES.length} structure types, and growing.
            </h2>
            <p className="mt-4 text-lg text-muted">
              Each structure follows its governing Caltrans standard plan, with
              the tables and detailing requirements built in. New structures
              are added the same way.
            </p>
          </div>
          <div className="shrink-0 rounded-xl border border-line bg-bg-alt px-5 py-4 font-mono text-xs text-muted">
            <span className="text-2xl font-bold text-ink">
              {STRUCTURES.length}
            </span>
            <br />
            supported templates
          </div>
        </div>

        <ul className="mt-12 grid grid-cols-1 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
          {STRUCTURES.map((s) => (
            <li
              key={s.name}
              className="flex items-center justify-between gap-3 bg-white px-5 py-4 transition-colors hover:bg-bg-alt"
            >
              <span className="text-[0.95rem] font-medium text-ink">
                {s.name}
              </span>
              <span className="shrink-0 font-mono text-xs text-faint">
                {s.plan}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
