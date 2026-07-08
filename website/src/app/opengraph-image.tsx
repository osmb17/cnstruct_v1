import { ImageResponse } from "next/og";
import { SITE } from "@/lib/site";

/**
 * Social share card (og:image + twitter:image, auto-wired by Next).
 * Brand palette from globals.css: ink #141414, steel #8a8f95, light steel
 * #c8ccd1. Rendered at build time with the default font (no remote fetches).
 */

export const alt = `${SITE.name}: ${SITE.tagline}`;
export const size = {
  width: 1200,
  height: 630,
};
export const contentType = "image/png";

export default function Image() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          padding: "80px",
          backgroundColor: "#141414",
        }}
      >
        {/* Thin steel accent rule above the wordmark */}
        <div
          style={{
            display: "flex",
            width: "112px",
            height: "4px",
            backgroundColor: "#8a8f95",
          }}
        />

        <div
          style={{
            display: "flex",
            marginTop: "44px",
            fontSize: "126px",
            fontWeight: 700,
            letterSpacing: "3px",
            color: "#ffffff",
            // The bundled default font ships a single (regular) weight, so
            // emulate the bold wordmark with sharp same-color shadows.
            textShadow:
              "2px 0 0 #ffffff, -2px 0 0 #ffffff, 0 2px 0 #ffffff, 0 -2px 0 #ffffff",
          }}
        >
          {SITE.name}
        </div>

        <div
          style={{
            display: "flex",
            marginTop: "28px",
            maxWidth: "920px",
            fontSize: "34px",
            lineHeight: 1.4,
            color: "#c8ccd1",
          }}
        >
          {SITE.tagline}
        </div>

        <div
          style={{
            display: "flex",
            marginTop: "60px",
            fontSize: "24px",
            letterSpacing: "7px",
            color: "#8a8f95",
          }}
        >
          {SITE.domain}
        </div>
      </div>
    ),
    {
      ...size,
    }
  );
}
