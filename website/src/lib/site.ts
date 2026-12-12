/**
 * Central site configuration for the CNSTRUCT investor / early-access site.
 *
 * Everything an editor is likely to change lives here: download links, the
 * contact address, the version string, and the supported-structure catalog.
 * Section components read from this file so copy and links stay in one place.
 */

export const SITE = {
  name: "CNSTRUCT",
  domain: "cnstruct.io",
  tagline: "Caltrans-standard rebar barlists and shop drawings, generated in seconds.",
  // Investor / early-access contact inbox.
  contactEmail: "vistasteelco@gmail.com",
  company: "Vista Steel",
  appVersion: "0.1.0",
  // The logged-in web app (sign up, subscribe, generate). Becomes app.cnstruct.io later.
  appUrl: "https://app.cnstruct.io",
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
  { href: "/#product", label: "Product" },
  { href: "/#how", label: "How it works" },
  { href: "/#three-d", label: "3D & AR" },
  { href: "/#structures", label: "Structures" },
  { href: "/#why", label: "Why CNSTRUCT" },
] as const;

/**
 * The structure catalog, mirrored from the engine's TEMPLATE_REGISTRY
 * (vistadetail/engine/templates/__init__.py). Update this list when a
 * template is added or retired; drafts stay off the site.
 * `plan` is the governing Caltrans standard-plan sheet (`General` where none applies).
 */
export const STRUCTURES: { name: string; plan: string }[] = [
  { name: "Straight Headwall", plan: "D89A / D89B" },
  { name: "L Headwall", plan: "D89A / D89B" },
  { name: "Junction Structure", plan: "D91A / D91B" },
  { name: "Box Culvert", plan: "D80" },
  { name: "Double Box Culvert", plan: "D81" },
  { name: "Box Culvert Wingwall (Types A-E)", plan: "D84 / D85" },
  { name: "Retaining Wall Type 1", plan: "B3-1A / B3-1B / B3-1C" },
  { name: "G Inlet (G1 / G3 / G4 / G5 / G6)", plan: "D72B / D72C" },
  { name: "G2 Inlet", plan: "D72B / D72C" },
  { name: "G2 Expanded Inlet", plan: "D72B / D72C" },
  { name: "G2 Inlet Top (replacement)", plan: "D72B / D72C" },
  { name: "G2 Expanded Inlet Top (replacement)", plan: "D72B / D72C" },
  { name: "GT1 Inlet", plan: "D72D / D73D" },
  { name: "GT2 Inlet", plan: "D72D / D73D" },
  { name: "GT3 Inlet", plan: "D72D / D73D" },
  { name: "GT4 Inlet", plan: "D72D / D73D" },
  { name: "GO Inlet", plan: "D72E" },
  { name: "GDO Inlet", plan: "D72E" },
  { name: "OS Inlet", plan: "D72A" },
  { name: "OL Inlet", plan: "D72A" },
  { name: "GOL Inlet", plan: "D72A" },
  { name: "Concrete Pipe Collar", plan: "General" },
  { name: "Pipe Encasement", plan: "General" },
  { name: "Flat Slab", plan: "General" },
  { name: "Slab on Grade", plan: "General" },
  { name: "Circular Cage", plan: "General" },
  { name: "Rectangular Cage", plan: "General" },
];

export const EXPORT_FORMATS = ["CSV", "XML", "Excel", "PDF", "DXF", "IFC"] as const;

/**
 * Baked showcase models for the 3D section. Files live in public/models/,
 * regenerated from the engine (same pipeline as the app's GLB export) —
 * every bar at true diameter, placed, and verified by the geometry gate.
 */
export const SHOWCASE_MODELS: { file: string; label: string; plan: string; note: string }[] = [
  {
    file: "/models/box-culvert.glb",
    label: "Box Culvert",
    plan: "D80",
    note: "8' x 6' barrel, 20' run: 423 bars",
  },
  {
    file: "/models/g2-inlet.glb",
    label: "G2 Inlet",
    plan: "D72B",
    note: "Standard body: 151 bars",
  },
  {
    file: "/models/headwall.glb",
    label: "Headwall",
    plan: "D89A",
    note: "8' x 5' wall: 85 bars",
  },
];
