/**
 * Central site configuration for the CNSTRUCT investor / download site.
 *
 * Everything an editor is likely to change lives here: download links, the
 * contact address, the version string, and the supported-structure catalog.
 * Section components read from this file so copy and links stay in one place.
 */

export const SITE = {
  name: "CNSTRUCT",
  domain: "cnstruct.io",
  tagline: "Caltrans-standard rebar barlists, generated in seconds.",
  // Investor / early-access contact. Change to your real inbox.
  contactEmail: "hello@cnstruct.io",
  company: "Vista Steel",
  appVersion: "0.1.0",
} as const;

/**
 * Flip to `true` once signed installers are published to GitHub Releases
 * (or wherever DOWNLOADS.*.url points). While `false`, the download buttons
 * become an honest "Request early access" mailto instead of a broken link —
 * no dead downloads in front of investors.
 */
export const RELEASE_READY = false;

export type Platform = "mac" | "windows";

export interface DownloadInfo {
  platform: Platform;
  label: string;
  /** Direct installer URL. Wired to a GitHub Releases asset path by default. */
  url: string;
  /** Per-platform availability — independent of the global RELEASE_READY gate. */
  ready: boolean;
  requirement: string;
  fileNote: string;
}

export const DOWNLOADS: Record<Platform, DownloadInfo> = {
  mac: {
    platform: "mac",
    label: "Download for Mac",
    url: "https://github.com/osmb17/cnstruct_v1/releases/latest/download/CNSTRUCT_universal.dmg",
    ready: true,
    requirement: "macOS 12 Monterey or later · Apple Silicon & Intel",
    fileNote: ".dmg · ~80 MB",
  },
  windows: {
    platform: "windows",
    label: "Download for Windows",
    url: "https://github.com/osmb17/cnstruct_v1/releases/latest/download/CNSTRUCT_x64-setup.exe",
    ready: false,
    requirement: "Windows 10/11 · 64-bit",
    fileNote: ".exe installer · coming soon",
  },
};

export const NAV_LINKS = [
  { href: "#product", label: "Product" },
  { href: "#how", label: "How it works" },
  { href: "#structures", label: "Structures" },
  { href: "#why", label: "Why CNSTRUCT" },
] as const;

/**
 * The structure catalog the engine supports, mirrored from the app README.
 * `plan` is the governing Caltrans standard-plan sheet (— where none applies).
 */
export const STRUCTURES: { name: string; plan: string }[] = [
  { name: "Headwall", plan: "D89A / D89B" },
  { name: "L-Headwall", plan: "D89A / D89B" },
  { name: "Junction Structure", plan: "D91A / D91B" },
  { name: "Box Culvert", plan: "D80" },
  { name: "Double Box Culvert", plan: "D81" },
  { name: "Wing Wall", plan: "D84 / D85" },
  { name: "G2 Expanded Inlet", plan: "D73A" },
  { name: "G-Type Inlets (G1–G6)", plan: "D74 / D75" },
  { name: "Retaining Wall", plan: "—" },
  { name: "Flat Slab / Dual Slab", plan: "—" },
  { name: "Spread Footing", plan: "—" },
  { name: "Pipe Encasement", plan: "—" },
  { name: "Collar", plan: "—" },
  { name: "Concrete Header", plan: "—" },
  { name: "Equipment Pad", plan: "—" },
  { name: "Slab on Grade", plan: "—" },
  { name: "Sound Wall", plan: "—" },
  { name: "Seatwall", plan: "—" },
];

export const EXPORT_FORMATS = ["CSV", "XML", "Excel", "PDF"] as const;
