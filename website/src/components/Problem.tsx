import { Clock, AlertTriangle, Users } from "./icons";

const PAINS = [
  {
    Icon: Clock,
    title: "Minutes, not hours",
    body: "Manually calculating bars, checking dimensions, and creating shop drawings can take hours. CNSTRUCT turns complex Caltrans structures into accurate barlists and shop drawings in minutes.",
  },
  {
    Icon: AlertTriangle,
    title: "Small Mistakes, Big Consequences",
    body: "Every dimension matters in rebar detailing. A small error in a bend, length, or quantity can create fabrication issues before the steel ever reaches the jobsite.",
  },
  {
    Icon: Users,
    title: "Experience That's Hard to Replace",
    body: "Decades of detailing knowledge lives with experienced detailers. CNSTRUCT helps turn that expertise into a repeatable process that can scale beyond one person.",
  },
];

export default function Problem() {
  return (
    <section className="border-b border-line bg-bg-alt">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="reveal mx-auto max-w-2xl text-center">
          <span className="font-mono text-xs uppercase tracking-widest text-faint">
            The problem
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
            Rebar detailing is time-consuming, complex, and highly dependent
            on manual calculations.
          </h2>
        </div>

        <div className="reveal mt-14 grid gap-6 md:grid-cols-3">
          {PAINS.map(({ Icon, title, body }) => (
            <div key={title} className="rounded-2xl border border-line bg-white p-7">
              <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-line bg-bg text-ink">
                <Icon className="h-5 w-5" />
              </span>
              <h3 className="mt-5 text-lg font-semibold text-ink">{title}</h3>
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
