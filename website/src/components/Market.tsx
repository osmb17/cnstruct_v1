import { SITE, STRUCTURES } from "@/lib/site";
import { ArrowRight } from "./icons";

const ROADMAP: { phase: string; label: string; notes: string[] }[] = [
  {
    phase: "Now",
    label: "Caltrans Standard Structures",
    notes: [
      `${STRUCTURES.length} structure templates, live in a subscription web app`,
      "Structure parameters → barlist & shop drawing generation",
      "3D models, on-site AR placement, and CAD export (DXF / IFC)",
      "Contractor order intake, cut planning, and an AI assistant grounded in the engine",
      "CNSTRUCT Takeoff: engineering plan intake → reinforcement interpretation → calculated barlist, with human review",
    ],
  },
  {
    phase: "Next",
    label: "Expanded Structure Library",
    notes: [
      "Building calculation models beyond standard plans using historical detailing data and common reinforced concrete structures such as foundations, grade beams, walls, slabs, and custom details.",
    ],
  },
  {
    phase: "Future",
    label: "Intelligent Plan Automation",
    notes: ["Extending CNSTRUCT Takeoff plan intake to more structure types and full drawing sets"],
  },
];

export default function Market() {
  return (
    <section id="investors" className="bg-black text-white">
      <div className="reveal mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-28">
        <div className="max-w-3xl">
          <span className="font-mono text-xs uppercase tracking-widest text-white/60">
            For investors & partners
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
            Building the foundation for intelligent rebar detailing.
          </h2>
          <p className="mt-5 text-lg leading-relaxed text-white/70">
            Every cast-in-place concrete structure requires accurate rebar
            detailing before it can be fabricated and built. Today, much of
            this knowledge lives inside manual calculations, spreadsheets, and
            years of specialized detailing experience.
          </p>
          <p className="mt-4 text-lg leading-relaxed text-white/70">
            CNSTRUCT converts rebar knowledge into structured software,
            starting with Caltrans standard structures as the foundation. By
            combining engineering requirements, historical detailing data, and
            real fabrication experience, CNSTRUCT is building the calculation
            framework needed to automate complex rebar detailing.
          </p>
        </div>

        <div className="mt-14 grid gap-4 sm:grid-cols-3">
          {ROADMAP.map((r, i) => (
            <div
              key={r.label}
              className="relative rounded-2xl border border-white/15 bg-white/[0.04] p-6"
            >
              <span className="font-mono text-xs uppercase tracking-widest text-white/60">
                {r.phase}
              </span>
              <h3 className="mt-3 text-lg font-semibold">{r.label}</h3>
              {r.notes.map((note) => (
                <p key={note.slice(0, 24)} className="mt-1.5 text-sm text-white/55">
                  {note}
                </p>
              ))}
              {i < ROADMAP.length - 1 && (
                <ArrowRight className="absolute -right-3 top-1/2 hidden h-5 w-5 -translate-y-1/2 text-white/25 sm:block" />
              )}
            </div>
          ))}
        </div>

        <p className="mt-12 max-w-3xl text-lg leading-relaxed text-white/70">
          A complete detailing system built on structured data and proven
          calculation logic. CNSTRUCT does not guess from drawings: it
          understands project requirements, applies detailing rules, and
          generates accurate barlists and shop drawings through a reliable
          calculation engine. Before a structure ships, its output is checked
          bar for bar against barlists produced by working fabricators.
        </p>

        <div className="mt-14 flex flex-col items-start gap-4 border-t border-white/10 pt-10 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-lg font-medium">
            Investing, partnering, or piloting CNSTRUCT on a project?
          </p>
          <a
            href={`mailto:${SITE.contactEmail}?subject=${encodeURIComponent(
              "CNSTRUCT investor / partnership inquiry",
            )}`}
            className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3.5 text-sm font-semibold text-ink transition-colors hover:bg-white/90"
          >
            Request the investor deck
            <ArrowRight className="h-4 w-4" />
          </a>
        </div>
      </div>
    </section>
  );
}
