"use client";

import { useEffect, useState } from "react";
import { AppleIcon, WindowsIcon } from "./icons";
import { DOWNLOADS, RELEASE_READY, SITE, type Platform } from "@/lib/site";

type Tone = "light" | "dark";

function platformHref(p: Platform): { href: string; live: boolean } {
  const d = DOWNLOADS[p];
  const live = RELEASE_READY && d.ready;
  if (live) return { href: d.url, live: true };
  // Honest fallback while installers aren't published: early-access mailto.
  const subject = encodeURIComponent(
    `Early access — ${SITE.name} for ${p === "mac" ? "Mac" : "Windows"}`,
  );
  return { href: `mailto:${SITE.contactEmail}?subject=${subject}`, live: false };
}

function Button({
  platform,
  primary,
  tone,
}: {
  platform: Platform;
  primary: boolean;
  tone: Tone;
}) {
  const d = DOWNLOADS[platform];
  const { href, live } = platformHref(platform);
  const Icon = platform === "mac" ? AppleIcon : WindowsIcon;

  const base =
    "group inline-flex items-center justify-center gap-3 rounded-xl px-6 py-3.5 text-sm font-semibold transition-colors w-full sm:w-auto";

  const styleMap: Record<Tone, { primary: string; secondary: string; sub: string }> = {
    light: {
      primary: "bg-ink text-white hover:bg-black",
      secondary: "border border-line-strong bg-white text-ink hover:border-ink",
      sub: primary ? "text-white/60" : "text-muted",
    },
    dark: {
      primary: "bg-white text-ink hover:bg-white/90",
      secondary:
        "border border-white/20 bg-white/[0.06] text-white hover:border-white/40",
      sub: primary ? "text-ink/70" : "text-white/55",
    },
  };

  const styles = primary ? styleMap[tone].primary : styleMap[tone].secondary;

  return (
    <a href={href} className={`${base} ${styles}`}>
      <Icon className="h-5 w-5" />
      <span className="flex flex-col items-start leading-tight">
        <span>{d.label}</span>
        <span className={`text-[0.7rem] font-normal ${styleMap[tone].sub}`}>
          {live ? d.fileNote : d.ready ? "Request early access" : "Coming soon"}
        </span>
      </span>
    </a>
  );
}

export default function DownloadButtons({ tone = "light" }: { tone?: Tone }) {
  // Order buttons so the visitor's own OS leads. Defaults to Mac-first (the
  // build that exists today) before hydration / on unknown platforms.
  const [order, setOrder] = useState<Platform[]>(["mac", "windows"]);

  useEffect(() => {
    const ua = navigator.userAgent.toLowerCase();
    if (ua.includes("win")) setOrder(["windows", "mac"]);
    else setOrder(["mac", "windows"]);
  }, []);

  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      {order.map((p, i) => (
        <Button key={p} platform={p} primary={i === 0} tone={tone} />
      ))}
    </div>
  );
}
