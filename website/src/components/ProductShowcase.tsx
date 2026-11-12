import { EXPORT_FORMATS } from "@/lib/site";
import { DEMO } from "@/lib/demo";
import ClassicDemo from "./ClassicDemo";

/**
 * Product showcase directly under the hero: a live, clickable CNSTRUCT Classic
 * demo. The data is real engine output (see lib/demo.ts and
 * scripts/bake_demo.py), not an illustration.
 */
export default function ProductShowcase() {
  return (
    <section
      id="product"
      className="relative z-10 mx-auto -mt-12 max-w-6xl px-5 pb-12 sm:-mt-20 sm:px-8"
    >
      <div className="animate-rise overflow-hidden rounded-2xl border border-line-strong bg-white shadow-[0_30px_70px_-32px_rgba(0,0,0,0.40)]">
        {/* window chrome */}
        <div className="flex items-center gap-2 border-b border-line bg-bg-alt px-4 py-3">
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="h-3 w-3 rounded-full bg-[#e1e1e1]" />
          <span className="ml-3 font-mono text-xs text-muted">
            CNSTRUCT · Rebar Detail Generator
          </span>
          <span className="ml-auto hidden items-center gap-1.5 sm:flex">
            {EXPORT_FORMATS.map((f) => (
              <span key={f} className="rounded border border-line px-2 py-0.5 font-mono text-[0.65rem] text-muted">
                {f}
              </span>
            ))}
          </span>
        </div>

        <ClassicDemo
          demos={DEMO.classic}
          engineCommit={DEMO.meta.engineCommit}
          generated={DEMO.meta.generated}
        />
      </div>
    </section>
  );
}
