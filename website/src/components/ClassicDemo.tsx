"use client";

import { useState } from "react";
import type { ClassicDemo as ClassicDemoData, DemoRow } from "@/lib/demo";

/**
 * Interactive Classic demo for the product showcase. Everything it shows is
 * real engine output baked by scripts/bake_demo.py: the inputs, the final
 * barlist values, and the shop-drawing sheets from the PDF export. Picking a
 * structure shows its drawing and barlist together. How the values are
 * calculated is deliberately not part of this page or its data.
 */

const pill = (on: boolean) =>
  on
    ? "rounded-lg bg-ink px-3.5 py-1.5 text-sm font-semibold text-white"
    : "rounded-lg border border-line px-3.5 py-1.5 text-sm font-medium text-muted transition-colors hover:border-line-strong hover:text-ink";

/** One bar: its final values, with the bar's note on a second line. */
function Row({ r, delay }: { r: DemoRow; delay: number }) {
  return (
    <>
      <tr
        style={{ animationDelay: `${delay}ms` }}
        className="demo-row text-ink"
      >
        <td className="px-1.5 pt-2 font-semibold sm:px-2">{r.mark}</td>
        <td className="px-1.5 pt-2 sm:px-2">{r.size}</td>
        <td className="px-1.5 pt-2 sm:px-2">{r.qty}</td>
        <td className="whitespace-nowrap px-1.5 pt-2 sm:px-2">{r.length}</td>
        <td className="px-1.5 pt-2 sm:px-2">
          {r.shapeSrc ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={r.shapeSrc}
              alt={`${r.shape} bar shape`}
              className="h-5 w-9 object-contain object-left mix-blend-multiply sm:w-12"
              loading="lazy"
            />
          ) : null}
        </td>
        <td className="px-1.5 pt-2 sm:px-2">{r.bend || "Str"}</td>
      </tr>
      <tr
        style={{ animationDelay: `${delay}ms` }}
        className="demo-row border-b border-line-soft"
      >
        <td colSpan={6} className="px-1.5 pb-2 pt-0.5 text-[0.7rem] text-muted sm:px-2">
          {r.notes}
          {r.flag ? (
            <span className="ml-2 rounded border border-line-strong px-1.5 py-0.5 text-[0.65rem] text-ink">
              Review flag
            </span>
          ) : null}
        </td>
      </tr>
    </>
  );
}

export default function ClassicDemo({
  demos,
  engineCommit,
  generated,
}: {
  demos: ClassicDemoData[];
  engineCommit: string;
  generated: string;
}) {
  const [active, setActive] = useState(0);
  const [sheet, setSheet] = useState(0);

  const demo = demos[active];
  const sheetIdx = Math.min(sheet, demo.sheets.length - 1);
  const current = demo.sheets[sheetIdx];

  function pick(i: number) {
    setActive(i);
    setSheet(0);
  }

  return (
    <div>
      {/* structure picker */}
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3 sm:px-5">
        <span className="mr-1 font-mono text-[0.7rem] uppercase tracking-widest text-faint">
          Structure
        </span>
        {demos.map((d, i) => (
          <button
            key={d.id}
            type="button"
            onClick={() => pick(i)}
            aria-pressed={i === active}
            className={pill(i === active)}
          >
            {d.template}
          </button>
        ))}
      </div>

      {/* inputs + totals */}
      <div
        key={demo.id}
        className="demo-swap flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-line px-4 py-3 sm:px-5"
      >
        <span className="flex items-center gap-2">
          <span className="text-sm font-semibold text-ink">{demo.template}</span>
          <span className="rounded bg-ink px-2 py-0.5 font-mono text-[0.65rem] text-white">
            {demo.plan}
          </span>
        </span>
        <dl className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-xs">
          {demo.inputs.map((f) => (
            <div key={f.name} className="flex gap-1.5">
              <dt className="text-muted">{f.label}</dt>
              <dd className="text-ink">{f.value}</dd>
            </div>
          ))}
        </dl>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        {/* shop drawing: first on mobile, left on desktop */}
        <div className="min-w-0 border-b border-line p-4 sm:p-5 lg:border-b-0 lg:border-r">
         <div className="lg:sticky lg:top-24">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Shop drawing</h3>
            <div className="flex flex-wrap gap-1.5">
              {demo.sheets.map((s, i) => (
                <button
                  key={s.src}
                  type="button"
                  onClick={() => setSheet(i)}
                  aria-pressed={i === sheetIdx}
                  className={
                    i === sheetIdx
                      ? "rounded-md bg-ink px-2.5 py-1 font-mono text-[0.7rem] text-white"
                      : "rounded-md border border-line px-2.5 py-1 font-mono text-[0.7rem] text-muted transition-colors hover:border-line-strong hover:text-ink"
                  }
                >
                  {s.name}
                </button>
              ))}
            </div>
          </div>
          <a
            href={current.src}
            target="_blank"
            rel="noopener"
            className="block overflow-hidden rounded-xl border border-line bg-white"
            aria-label={`Open the ${current.name} sheet at full size`}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              key={current.src}
              src={current.src}
              width={current.w}
              height={current.h}
              alt={`${demo.template} shop drawing sheet: ${current.name}, with bar marks called out on leaders`}
              className="demo-swap h-auto w-full"
            />
          </a>
          <p className="mt-2 font-mono text-[0.7rem] text-faint">
            Sheet from the PDF export. Marks on the leaders match the barlist.
            Select the sheet to open it full size.
          </p>
         </div>
        </div>

        {/* barlist: final values only */}
        <div className="min-w-0 p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Barlist</h3>
            <span className="font-mono text-xs text-muted">
              {demo.rows.length} marks · {demo.totalBars.toLocaleString("en-US")} bars ·{" "}
              {demo.totalWeightLb.toLocaleString("en-US")} lb
            </span>
          </div>
          <div key={demo.id} className="overflow-x-auto">
            <table className="w-full border-collapse text-left font-mono text-xs">
              <thead>
                <tr className="border-b border-line-strong text-muted">
                  {["Mark", "Size", "Qty", "Length", "Shape", "Bend"].map((h) => (
                    <th key={h} scope="col" className="px-1.5 py-2 font-medium sm:px-2">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {demo.rows.map((r, i) => (
                  <Row key={r.mark} r={r} delay={i * 35} />
                ))}
              </tbody>
            </table>
          </div>

          <p className="mt-4 border-t border-line-soft pt-3 font-mono text-[0.7rem] text-faint">
            Representative output. Every bar is calculated to the governing
            Caltrans standard plan, ready for fabrication and review.
          </p>
          <p className="mt-1 font-mono text-[0.7rem] text-faint">
            Generated by the CNSTRUCT engine at the template&apos;s default
            dimensions (build {engineCommit}, {generated}).
          </p>
        </div>
      </div>
    </div>
  );
}
