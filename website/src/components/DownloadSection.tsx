import DownloadButtons from "./DownloadButtons";
import { DOWNLOADS, SITE } from "@/lib/site";

export default function DownloadSection() {
  return (
    <section id="download" className="border-t border-line bg-bg-alt">
      <div className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-24">
        <div className="relative overflow-hidden rounded-3xl bg-charcoal px-6 py-14 text-center text-white sm:px-12">
          <div className="bg-grid-dark bg-grid-fade pointer-events-none absolute inset-0" />
          <div className="hero-glow pointer-events-none absolute inset-0" />
          <div className="relative mx-auto max-w-2xl">
            <h2 className="text-3xl font-bold tracking-tight sm:text-4xl">
              Generate your first barlist today.
            </h2>
            <p className="mt-4 text-lg text-white/65">
              Download the desktop app for Mac or Windows. Free to try — no
              account needed to run a barlist.
            </p>

            <div className="mt-9 flex justify-center">
              <DownloadButtons tone="dark" />
            </div>

            <div className="mt-8 flex flex-col items-center justify-center gap-2 font-mono text-xs text-white/45 sm:flex-row sm:gap-8">
              <span>{DOWNLOADS.mac.requirement}</span>
              <span className="hidden sm:inline">·</span>
              <span>{DOWNLOADS.windows.requirement}</span>
            </div>
            <p className="mt-4 font-mono text-xs text-white/45">
              Version {SITE.appVersion}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
