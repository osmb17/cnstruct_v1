/**
 * JSX typing for the <model-viewer> web component (@google/model-viewer).
 * React 19 renders unknown dashed props as attributes, so declaring the
 * element with its attribute names is all the integration we need.
 */
import type * as React from "react";

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "model-viewer": React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement>,
        HTMLElement
      > & {
        src?: string;
        alt?: string;
        "camera-controls"?: boolean;
        "auto-rotate"?: boolean;
        "rotation-per-second"?: string;
        "shadow-intensity"?: string;
        "camera-orbit"?: string;
        "interaction-prompt"?: string;
        "touch-action"?: string;
        exposure?: string;
      };
    }
  }
}
