"use client";

import { useEffect, useRef, useState } from "react";
import type { ProDemo } from "@/lib/demo";

/**
 * CNSTRUCT PRO concept walkthrough: plan upload, reinforcement interpretation,
 * calculated barlist, human review.
 *
 * This is a CONCEPT section and says so on the page. The plan sheet is drawn
 * here as an SVG (it is not a real job) and nothing is uploaded or interpreted
 * in the browser. The barlist in steps 3 and 4 is real: scripts/bake_demo.py
 * runs the Classic Circular Cage template on the values the sheet calls out.
 */

const STEPS = [
  {
    n: "01",
    title: "Upload the plan",
    body: "Start from the engineering plan sheet instead of typed dimensions.",
  },
  {
    n: "02",
    title: "Interpret the reinforcement",
    body: "PRO reads the callouts and dimensions and proposes values, each tied to where it was read on the sheet.",
  },
  {
    n: "03",
    title: "Calculate the barlist",
    body: "The proposed values run through the same calculation engine as CNSTRUCT Classic.",
  },
  {
    n: "04",
    title: "Human review",
    body: "A person checks every row against the sheet before anything is released.",
  },
];

const STEP_MS = 5200;

/** Regions of the sheet that step 2 highlights, numbered to match the list. */
const READS: { id: number; x: number; y: number; w: number; h: number }[] = [
  { id: 1, x: 62, y: 262, w: 96, h: 20 },
  { id: 2, x: 22, y: 118, w: 22, h: 60 },
  { id: 3, x: 180, y: 78, w: 104, h: 18 },
  { id: 4, x: 180, y: 128, w: 112, h: 18 },
  { id: 5, x: 180, y: 178, w: 80, h: 18 },
];

function PlanSheet({ step }: { step: number }) {
  const ties = Array.from({ length: 10 }, (_, i) => 56 + i * 20.5);
  const dots = Array.from({ length: 8 }, (_, i) => {
    const a = (i / 8) * Math.PI * 2 - Math.PI / 2;
    return { x: 346 + Math.cos(a) * 30, y: 118 + Math.sin(a) * 30 };
  });
  return (
    <svg
      viewBox="0 0 420 320"
      className="h-auto w-full"
      role="img"
      aria-label="Illustrative engineering plan sheet: a drilled pier detail, 3 feet in diameter and 10 feet deep, calling out eight number 6 vertical bars, number 4 ties at 12 inches on center, and 3 inches clear cover"
    >
      <rect x="1" y="1" width="418" height="318" rx="4" fill="#ffffff" stroke="#b9bdc2" />
      <rect x="10" y="10" width="400" height="300" fill="none" stroke="#141414" strokeWidth="1" />

      {/* elevation */}
      <line x1="40" y1="44" x2="180" y2="44" stroke="#141414" strokeWidth="1.4" />
      <path d="M44 44l-6 7M56 44l-6 7M68 44l-6 7M164 44l-6 7M176 44l-6 7" stroke="#8a8f95" strokeWidth="1" />
      <rect x="70" y="44" width="80" height="208" fill="#f0f1f2" stroke="#141414" strokeWidth="1.6" />
      {[80, 96, 110, 124, 140].map((x) => (
        <line key={x} x1={x} y1="52" x2={x} y2="244" stroke="#141414" strokeWidth="1.3" />
      ))}
      {ties.map((y) => (
        <line key={y} x1="78" y1={y} x2="142" y2={y} stroke="#565a5e" strokeWidth="1" />
      ))}

      {/* depth dimension */}
      <line x1="52" y1="44" x2="52" y2="252" stroke="#141414" strokeWidth="0.8" />
      <line x1="47" y1="44" x2="57" y2="44" stroke="#141414" strokeWidth="0.8" />
      <line x1="47" y1="252" x2="57" y2="252" stroke="#141414" strokeWidth="0.8" />
      <text x="37" y="148" fontSize="10" fontFamily="monospace" fill="#141414" textAnchor="middle" transform="rotate(-90 37 148)">
        10&apos;-0&quot;
      </text>

      {/* diameter dimension */}
      <line x1="70" y1="262" x2="150" y2="262" stroke="#141414" strokeWidth="0.8" />
      <line x1="70" y1="257" x2="70" y2="267" stroke="#141414" strokeWidth="0.8" />
      <line x1="150" y1="257" x2="150" y2="267" stroke="#141414" strokeWidth="0.8" />
      <text x="110" y="277" fontSize="10" fontFamily="monospace" fill="#141414" textAnchor="middle">
        Ø 3&apos;-0&quot; PIER
      </text>

      {/* callouts */}
      <path d="M124 90H180" stroke="#141414" strokeWidth="0.8" />
      <circle cx="124" cy="90" r="1.8" fill="#141414" />
      <text x="184" y="91" fontSize="9.5" fontFamily="monospace" fill="#141414">8-#6 VERT. BARS</text>
      <path d="M142 138H180" stroke="#141414" strokeWidth="0.8" />
      <circle cx="142" cy="138" r="1.8" fill="#141414" />
      <text x="184" y="141" fontSize="9.5" fontFamily="monospace" fill="#141414">#4 TIES @ 12&quot; O.C.</text>
      <path d="M150 188H180" stroke="#141414" strokeWidth="0.8" />
      <circle cx="150" cy="188" r="1.8" fill="#141414" />
      <text x="184" y="191" fontSize="9.5" fontFamily="monospace" fill="#141414">3&quot; CLR. TYP.</text>

      {/* section */}
      <circle cx="346" cy="118" r="44" fill="#f0f1f2" stroke="#141414" strokeWidth="1.6" />
      <circle cx="346" cy="118" r="35" fill="none" stroke="#565a5e" strokeWidth="1.2" />
      {dots.map((d, i) => (
        <circle key={i} cx={d.x} cy={d.y} r="2.6" fill="#141414" />
      ))}
      <text x="346" y="180" fontSize="9" fontFamily="monospace" fill="#141414" textAnchor="middle">SECTION A-A</text>

      {/* title block */}
      <line x1="10" y1="288" x2="410" y2="288" stroke="#141414" strokeWidth="1" />
      <text x="18" y="302" fontSize="9" fontFamily="monospace" fill="#141414" fontWeight="700">PIER DETAIL</text>
      <text x="402" y="302" fontSize="7.5" fontFamily="monospace" fill="#565a5e" textAnchor="end">
        ILLUSTRATIVE SHEET · NOT A REAL PROJECT
      </text>

      {/* what PRO read (steps 2+) */}
      <g className={`pro-reads ${step >= 1 ? "is-on" : ""}`} aria-hidden="true">
        {READS.map((r, i) => (
          <g key={r.id} style={{ transitionDelay: `${i * 110}ms` }} className="pro-read">
            <rect x={r.x} y={r.y} width={r.w} height={r.h} rx="3" fill="rgba(20,20,20,0.07)" stroke="#141414" strokeWidth="1.2" strokeDasharray="4 3" />
            <circle cx={r.x + r.w} cy={r.y} r="7.5" fill="#141414" />
            <text x={r.x + r.w} y={r.y + 3.2} fontSize="9" fontFamily="monospace" fill="#ffffff" textAnchor="middle" fontWeight="700">
              {r.id}
            </text>
          </g>
        ))}
      </g>
    </svg>
  );
}

export default function ProConcept({ pro }: { pro: ProDemo }) {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const [approved, setApproved] = useState(false);

  // Start the walkthrough once, when the stage itself is on screen (not just
  // the heading above it), and only for visitors who have not asked for
  // reduced motion.
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          io.disconnect();
          setPlaying(true);
        }
      },
      { threshold: 0.5 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!playing) return;
    const t = window.setTimeout(() => {
      if (step >= STEPS.length - 1) setPlaying(false);
      else setStep(step + 1);
    }, STEP_MS);
    return () => window.clearTimeout(t);
  }, [playing, step]);

  function go(i: number) {
    setPlaying(false);
    setStep(i);
  }

  const val = (name: string) => pro.inputs.find((f) => f.name === name)?.value ?? "";
  const reads = [
    { id: 1, label: "Hole diameter", value: val("hole_diameter_ft"), from: "Ø 3'-0\" PIER" },
    { id: 2, label: "Hole depth", value: val("cage_depth_ft"), from: "10'-0\"" },
    { id: 3, label: "Vertical bars", value: `${val("vert_count")} × ${val("vert_bar_size")}`, from: "8-#6 VERT. BARS" },
    { id: 4, label: "Ties", value: `${val("ring_bar_size")} @ ${val("ring_spacing_in")} oc`, from: "#4 TIES @ 12\" O.C." },
    { id: 5, label: "Clear cover", value: val("cover_in"), from: "3\" CLR. TYP." },
  ];
  const allChecked = pro.rows.every((r) => checked[r.mark]);

  return (
    <section
      id="pro"
      aria-labelledby="pro-heading"
      className="relative overflow-hidden border-b border-line bg-black"
    >
      <div aria-hidden="true" className="bg-grid-dark pointer-events-none absolute inset-0 opacity-60" />
      <div className="reveal relative mx-auto max-w-6xl px-5 py-20 text-white sm:px-8 sm:py-24">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-mono text-xs uppercase tracking-widest text-steel">
              CNSTRUCT PRO
            </span>
            <span className="rounded-full border border-white/25 px-3 py-1 font-mono text-[0.7rem] uppercase tracking-wider text-white/80">
              Concept preview · In development
            </span>
          </div>
          <h2 id="pro-heading" className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
            From engineering plans to a reviewed barlist.
          </h2>
          <p className="mt-4 text-lg text-white/65">
            CNSTRUCT PRO is in development. It is intended to start from the
            engineering plans instead of typed dimensions: upload a plan, let
            PRO interpret the reinforcement, calculate the barlist, and put it
            in front of a person for review. The walkthrough below shows the
            intended workflow.
          </p>
        </div>

        {/* stepper */}
        <ol className="mt-10 grid grid-cols-2 gap-2 md:grid-cols-4">
          {STEPS.map((s, i) => {
            const on = i === step;
            return (
              <li key={s.n}>
                <button
                  type="button"
                  onClick={() => go(i)}
                  aria-current={on ? "step" : undefined}
                  className={`relative h-full w-full overflow-hidden rounded-xl border px-4 py-3 text-left transition-colors ${
                    on
                      ? "border-white/40 bg-white/10"
                      : "border-white/10 bg-white/[0.03] hover:border-white/25"
                  }`}
                >
                  <span className={`font-mono text-xs ${i <= step ? "text-white" : "text-steel"}`}>
                    {s.n}
                  </span>
                  <span className={`mt-1 block text-sm font-semibold ${on ? "text-white" : "text-white/70"}`}>
                    {s.title}
                  </span>
                  {on && playing ? (
                    <span
                      key={step}
                      aria-hidden="true"
                      className="pro-progress absolute bottom-0 left-0 h-0.5 w-full origin-left bg-white/70"
                      style={{ animationDuration: `${STEP_MS}ms` }}
                    />
                  ) : null}
                </button>
              </li>
            );
          })}
        </ol>

        {/* stage */}
        <div ref={stageRef} className="mt-4 overflow-hidden rounded-2xl border border-white/10 bg-graphite">
          <div className="flex flex-wrap items-center gap-3 border-b border-white/10 px-4 py-3">
            <span className="font-mono text-xs text-white/65">
              Illustrative walkthrough · step {step + 1} of {STEPS.length}
            </span>
            <button
              type="button"
              onClick={() => {
                if (!playing && step >= STEPS.length - 1) setStep(0);
                setPlaying(!playing);
              }}
              aria-pressed={playing}
              className="ml-auto rounded-lg border border-white/20 px-3 py-1 font-mono text-xs text-white/80 transition-colors hover:border-white/40 hover:text-white"
            >
              {playing ? "Pause" : step >= STEPS.length - 1 ? "Replay" : "Play"}
            </button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
            <div className="border-b border-white/10 p-5 lg:border-b-0 lg:border-r">
              <div className="mb-3 flex items-center justify-between font-mono text-xs text-white/65">
                <span>pier-detail.pdf · sheet 1 of 1</span>
                <span>Illustrative</span>
              </div>
              <PlanSheet step={step} />
            </div>

            <div key={step} aria-live="polite" className="demo-swap min-h-[23rem] p-5 sm:p-6">
              <p className="font-mono text-xs text-steel">{STEPS[step].n}</p>
              <h3 className="mt-1 text-xl font-semibold">{STEPS[step].title}</h3>
              <p className="mt-2 text-[0.95rem] leading-relaxed text-white/65">
                {STEPS[step].body}
              </p>

              {step === 0 ? (
                <div className="mt-6 rounded-xl border border-dashed border-white/25 bg-white/[0.03] p-5">
                  <div className="flex items-center justify-between gap-3 font-mono text-xs">
                    <span className="text-white">pier-detail.pdf</span>
                    <span className="text-white/65">1 sheet</span>
                  </div>
                  <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/10">
                    <div className="pro-upload h-full w-full origin-left rounded-full bg-white/80" />
                  </div>
                  <p className="mt-3 font-mono text-[0.7rem] text-white/65">
                    Example sheet drawn for this page. Nothing is uploaded here.
                  </p>
                </div>
              ) : null}

              {step === 1 ? (
                <ul className="mt-5 divide-y divide-white/10 rounded-xl border border-white/10">
                  {reads.map((r, i) => (
                    <li
                      key={r.id}
                      style={{ animationDelay: `${i * 110}ms` }}
                      className="demo-row flex items-center gap-3 px-3 py-2.5"
                    >
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white font-mono text-[0.7rem] font-bold text-ink">
                        {r.id}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm text-white">{r.label}</span>
                        <span className="block truncate font-mono text-[0.7rem] text-white/65">
                          read from “{r.from}”
                        </span>
                      </span>
                      <span className="font-mono text-sm font-semibold text-white">{r.value}</span>
                    </li>
                  ))}
                </ul>
              ) : null}

              {step === 2 ? (
                <div className="mt-5">
                  <div className="overflow-x-auto rounded-xl border border-white/10">
                    <table className="w-full border-collapse text-left font-mono text-xs">
                      <thead>
                        <tr className="border-b border-white/15 text-white/65">
                          {["Mark", "Size", "Qty", "Length", "Notes"].map((h) => (
                            <th key={h} scope="col" className="px-3 py-2 font-medium">
                              {h}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {pro.rows.map((r, i) => (
                          <tr
                            key={r.mark}
                            style={{ animationDelay: `${i * 110}ms` }}
                            className="demo-row border-b border-white/10 last:border-b-0"
                          >
                            <td className="px-3 py-2 font-semibold text-white">{r.mark}</td>
                            <td className="px-3 py-2">{r.size}</td>
                            <td className="px-3 py-2">{r.qty}</td>
                            <td className="whitespace-nowrap px-3 py-2">{r.length}</td>
                            <td className="px-3 py-2 text-white/65">{r.notes}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <ul className="mt-3 space-y-1 font-mono text-[0.7rem] text-white/65">
                    {pro.rows.map((r) => (
                      <li key={r.mark} className="break-words">
                        {r.mark}: {r.why.find((w) => w.includes("=") && w.includes(r.length)) ?? r.why[0]}
                      </li>
                    ))}
                  </ul>
                  <p className="mt-3 font-mono text-[0.7rem] text-white/65">
                    {pro.totalBars} bars · {pro.totalWeightLb} lb. Calculated by
                    the CNSTRUCT Classic engine ({pro.template} template) from
                    the values on the sheet.
                  </p>
                </div>
              ) : null}

              {step === 3 ? (
                <div className="mt-5">
                  <ul className="divide-y divide-white/10 rounded-xl border border-white/10">
                    {pro.rows.map((r) => (
                      <li key={r.mark} className="px-3 py-2.5">
                        <label className="flex cursor-pointer items-start gap-3">
                          <input
                            type="checkbox"
                            checked={!!checked[r.mark]}
                            disabled={approved}
                            onChange={(e) => {
                              setPlaying(false);
                              setChecked({ ...checked, [r.mark]: e.target.checked });
                            }}
                            className="mt-0.5 h-4 w-4 shrink-0 accent-white"
                          />
                          <span className="min-w-0 flex-1 font-mono text-xs">
                            <span className="text-white">
                              {r.mark} · {r.qty} × {r.size} @ {r.length}
                            </span>
                            <span className="block text-white/65">{r.notes}</span>
                            {r.flag ? (
                              <span className="mt-1.5 block rounded border border-white/25 px-2 py-1 text-white/80">
                                Engine review flag: {r.flag}
                              </span>
                            ) : null}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      disabled={!allChecked || approved}
                      onClick={() => setApproved(true)}
                      className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-ink transition-colors hover:bg-white/90 disabled:cursor-not-allowed disabled:bg-white/15 disabled:text-white/50"
                    >
                      {approved ? "Approved" : "Approve barlist"}
                    </button>
                    <span className="font-mono text-[0.7rem] text-white/65" role="status">
                      {approved
                        ? "Reviewed and approved by a person. Demo only, nothing is sent."
                        : allChecked
                          ? "Every row checked. Ready for sign-off."
                          : "Check each row against the sheet to enable sign-off."}
                    </span>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        <p className="mt-4 max-w-3xl font-mono text-[0.7rem] leading-relaxed text-white/65">
          Concept demonstration. The sheet is drawn for this page and is not a
          real project. Plan interpretation is in development and is not a
          production feature. The barlist shown is calculated by the CNSTRUCT
          Classic engine from the values called out on the sheet.
        </p>
      </div>
    </section>
  );
}
