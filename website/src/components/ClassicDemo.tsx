"use client";

import { useState } from "react";
import type { ClassicDemo as ClassicDemoData, DemoRow } from "@/lib/demo";

/**
 * Interactive Classic demo for the product showcase. Everything it shows is
 * real engine output baked by scripts/bake_demo.py: the inputs, the barlist,
 * the per-bar reasoning lines, and the shop-drawing sheets from the PDF export.
 */

type View = "barlist" | "drawing";

const pill = (on: boolean) =>
  on
    ? "rounded-lg bg-ink px-3.5 py-1.5 text-sm font-semibold text-white"
    : "rounded-lg border border-line px-3.5 py-1.5 text-sm font-medium text-muted transition-colors hover:border-line-strong hover:text-ink";

function firstBent(rows: DemoRow[]) {
  const i = rows.findIndex((r) => Object.keys(r.legs).length > 0);
  return i < 0 ? 0 : i;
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
  const [view, setView] = useState<View>("barlist");
  const [selected, setSelected] = useState(() => firstBent(demos[0].rows));
  const [sheet, setSheet] = useState(1);

  const demo = demos[active];
  const row = demo.rows[Math.min(selected, demo.rows.length - 1)];
  const sheetIdx = Math.min(sheet, demo.sheets.length - 1);
  const current = demo.sheets[sheetIdx];

  function pick(i: number) {
    setActive(i);
    setSelected(firstBent(demos[i].rows));
    setSheet(1);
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

      <div className="grid grid-cols-1 lg:grid-cols-[290px_1fr]">
        {/* left: structure + inputs */}
        <div className="border-b border-line p-5 lg:border-b-0 lg:border-r">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-semibold text-ink">{demo.template}</span>
            <span className="rounded bg-ink px-2 py-0.5 font-mono text-[0.65rem] text-white">
              {demo.plan}
            </span>
          </div>
          <dl key={demo.id} className="demo-swap space-y-2 font-mono text-xs">
            {demo.inputs.map((f) => (
              <div
                key={f.name}
                className="flex items-center justify-between gap-3 border-b border-line-soft pb-1.5"
              >
                <dt className="text-muted">{f.label}</dt>
                <dd className="text-right text-ink">{f.value}</dd>
              </div>
            ))}
          </dl>
          <dl className="mt-5 grid grid-cols-3 gap-2 text-center">
            {[
              ["Marks", demo.rows.length.toLocaleString("en-US")],
              ["Bars", demo.totalBars.toLocaleString("en-US")],
              ["Weight", `${demo.totalWeightLb.toLocaleString("en-US")} lb`],
            ].map(([k, v]) => (
              <div key={k} className="rounded-lg border border-line bg-bg px-2 py-2.5">
                <dd className="font-mono text-sm font-semibold text-ink">{v}</dd>
                <dt className="mt-0.5 font-mono text-[0.65rem] uppercase tracking-wider text-faint">
                  {k}
                </dt>
              </div>
            ))}
          </dl>
          <button
            type="button"
            onClick={() => {
              setSheet(0);
              setView("drawing");
            }}
            className="group mt-5 hidden w-full overflow-hidden rounded-lg border border-line bg-white text-left transition-colors hover:border-line-strong lg:block"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              key={demo.sheets[0].src}
              src={demo.sheets[0].src}
              width={demo.sheets[0].w}
              height={demo.sheets[0].h}
              alt=""
              className="demo-swap h-auto w-full"
              loading="lazy"
            />
            <span className="block border-t border-line px-3 py-2 font-mono text-[0.7rem] text-muted group-hover:text-ink">
              View shop drawing sheets →
            </span>
          </button>
        </div>

        {/* right: barlist / shop drawing */}
        <div className="min-w-0 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-lg border border-line bg-bg p-0.5">
              {(
                [
                  ["barlist", "Barlist"],
                  ["drawing", "Shop drawing"],
                ] as [View, string][]
              ).map(([v, label]) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setView(v)}
                  aria-pressed={view === v}
                  className={
                    view === v
                      ? "rounded-md bg-white px-3 py-1 text-sm font-semibold text-ink shadow-sm"
                      : "rounded-md px-3 py-1 text-sm font-medium text-muted transition-colors hover:text-ink"
                  }
                >
                  {label}
                </button>
              ))}
            </div>
            <span className="font-mono text-xs text-muted">
              {demo.rows.length} marks · {demo.totalBars.toLocaleString("en-US")} bars
            </span>
          </div>

          {view === "barlist" ? (
            <div key={`${demo.id}-bl`}>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left font-mono text-xs">
                  <thead>
                    <tr className="border-b border-line-strong text-muted">
                      {["Mark", "Size", "Qty", "Length", "Shape", "Bend"].map((h) => (
                        <th key={h} scope="col" className="px-1.5 py-2 font-medium sm:px-2">
                          {h}
                        </th>
                      ))}
                      <th scope="col" className="hidden px-2 py-2 font-medium md:table-cell">
                        Notes
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {demo.rows.map((r, i) => {
                      const on = i === selected;
                      return (
                        <tr
                          key={r.mark}
                          onClick={() => setSelected(i)}
                          style={{ animationDelay: `${i * 35}ms` }}
                          className={`demo-row cursor-pointer border-b border-line-soft text-ink transition-colors ${
                            on ? "bg-bg" : "hover:bg-bg/60"
                          }`}
                        >
                          <td className="px-1.5 py-1.5 sm:px-2 font-semibold">
                            <button
                              type="button"
                              aria-pressed={on}
                              aria-label={`Mark ${r.mark}, show calculation`}
                              className="rounded px-1 py-0.5 underline decoration-line-strong underline-offset-4"
                            >
                              {r.mark}
                            </button>
                          </td>
                          <td className="px-1.5 py-1.5 sm:px-2">{r.size}</td>
                          <td className="px-1.5 py-1.5 sm:px-2">{r.qty}</td>
                          <td className="whitespace-nowrap px-1.5 py-1.5 sm:px-2">{r.length}</td>
                          <td className="px-1.5 py-1.5 sm:px-2">
                            {r.shapeSrc ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={r.shapeSrc}
                                alt={`${r.shape} bar shape`}
                                className="h-5 w-9 object-contain sm:w-12 object-left mix-blend-multiply"
                                loading="lazy"
                              />
                            ) : null}
                          </td>
                          <td className="px-1.5 py-1.5 sm:px-2">{r.bend || "Str"}</td>
                          <td className="hidden px-2 py-1.5 text-muted md:table-cell">
                            {r.notes}
                            {r.flag ? (
                              <span className="ml-2 rounded border border-line-strong px-1.5 py-0.5 text-[0.65rem] text-ink">
                                Review flag
                              </span>
                            ) : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* per-bar reasoning, straight from the engine log */}
              <div
                key={row.mark}
                aria-live="polite"
                className="demo-swap mt-4 rounded-xl border border-line bg-bg p-4"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                  <p className="text-sm font-semibold text-ink">
                    How mark {row.mark} was calculated
                  </p>
                  <p className="font-mono text-[0.7rem] text-faint">{row.ref}</p>
                </div>
                <p className="mt-1 font-mono text-xs text-muted">
                  {row.qty} × {row.size} @ {row.length}
                  {row.notes ? ` · ${row.notes}` : ""}
                </p>
                <ul className="mt-3 space-y-1.5 border-l-2 border-line-strong pl-3 font-mono text-[0.72rem] leading-relaxed text-ink">
                  {row.why.map((w) => (
                    <li key={w} className="break-words">
                      {w}
                    </li>
                  ))}
                </ul>
                {Object.keys(row.legs).length > 0 ? (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {Object.entries(row.legs).map(([k, v]) => (
                      <span
                        key={k}
                        className="rounded border border-line bg-white px-2 py-0.5 font-mono text-[0.7rem] text-ink"
                      >
                        <span className="text-faint">{k}</span> {v}
                      </span>
                    ))}
                  </div>
                ) : null}
                {row.flag ? (
                  <p className="mt-3 rounded-lg border border-line-strong bg-white px-3 py-2 font-mono text-[0.7rem] text-ink">
                    <span className="font-semibold">Review flag:</span> {row.flag}
                  </p>
                ) : null}
              </div>
              <p className="mt-2 font-mono text-[0.7rem] text-faint">
                Select a mark to see its calculation.
              </p>
            </div>
          ) : (
            <div key={`${demo.id}-dr`} className="demo-swap">
              <div className="mb-3 flex flex-wrap gap-1.5">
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
                  loading="lazy"
                />
              </a>
              <p className="mt-2 font-mono text-[0.7rem] text-faint">
                Sheet from the PDF export. Marks on the leaders match the barlist.
                Select the sheet to open it full size.
              </p>
            </div>
          )}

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
