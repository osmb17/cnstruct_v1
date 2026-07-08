import type { Metadata } from "next";
import Link from "next/link";
import Nav from "@/components/Nav";
import Footer from "@/components/Footer";
import { SITE } from "@/lib/site";

export const metadata: Metadata = {
  title: "Page not found",
};

/**
 * Branded 404 for any unmatched URL. Mirrors the hero styling (steel
 * background, engineering grid, mono badge) so a dead link still lands
 * on-brand.
 */
export default function NotFound() {
  return (
    <>
      <Nav />
      <main className="flex-1">
        <section className="relative overflow-hidden bg-bg-alt">
          <div className="bg-grid bg-grid-fade pointer-events-none absolute inset-0" />

          <div className="relative mx-auto flex max-w-6xl flex-col items-center px-5 py-28 text-center sm:px-8 sm:py-40">
            <span className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-white px-3.5 py-1.5 font-mono text-xs tracking-tight text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-ink" />
              404
            </span>

            <h1 className="mt-7 text-balance text-4xl font-bold leading-[1.05] tracking-tight text-ink sm:text-5xl">
              Page not found.
            </h1>

            <p className="mt-5 max-w-md text-pretty text-lg leading-relaxed text-muted">
              The page you are looking for may have moved, or the address was
              mistyped.
            </p>

            <div className="mt-9 flex flex-col items-center gap-4 sm:flex-row sm:gap-7">
              <Link
                href="/"
                className="inline-flex items-center justify-center rounded-xl bg-ink px-6 py-3.5 text-sm font-semibold text-white transition-colors hover:bg-black"
              >
                Back to home
              </Link>
              <a
                href={SITE.appUrl}
                className="text-sm font-medium text-muted underline-offset-4 transition-colors hover:text-ink hover:underline"
              >
                Open the app
              </a>
            </div>
          </div>
        </section>
      </main>
      <Footer />
    </>
  );
}
