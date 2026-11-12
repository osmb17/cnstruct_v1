/**
 * Typed access to the baked homepage demo data.
 *
 * demoData.json is written by scripts/bake_demo.py, which runs the real
 * CNSTRUCT Classic engine (same code path as the app's generate + PDF export).
 * Do not hand-edit the JSON: re-run the script instead, so the homepage can
 * never show a number the product would not produce.
 */
import raw from "./demoData.json";

export interface DemoInput {
  name: string;
  label: string;
  value: string;
}

export interface DemoRow {
  mark: string;
  ruleMark: string;
  size: string;
  qty: number;
  length: string;
  shape: string;
  bend: string;
  /** Bar-shape art from the app's Type column (file in public/demo). */
  shapeSrc: string;
  legs: Record<string, string>;
  notes: string;
  ref: string;
  /** Engine review flag, empty when the row carries none. */
  flag: string;
  /** The engine's own reasoning lines for this bar, verbatim. */
  why: string[];
}

export interface DemoSheet {
  name: string;
  src: string;
  w: number;
  h: number;
}

export interface ClassicDemo {
  id: string;
  template: string;
  plan: string;
  templateVersion: string;
  inputs: DemoInput[];
  rows: DemoRow[];
  totalBars: number;
  totalWeightLb: number;
  sheets: DemoSheet[];
}

export interface ProDemo {
  template: string;
  templateVersion: string;
  inputs: DemoInput[];
  rows: DemoRow[];
  checks: string[];
  totalBars: number;
  totalWeightLb: number;
}

export interface DemoData {
  meta: { engineCommit: string; generated: string };
  classic: ClassicDemo[];
  pro: ProDemo;
}

export const DEMO = raw as DemoData;
