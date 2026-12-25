import "@fontsource-variable/schibsted-grotesk/wght.css";
import "@fontsource/stix-two-text/400.css";
import "@fontsource/stix-two-text/600.css";
import "katex/dist/katex.min.css";
import "./styles.css";
import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { TooltipProvider } from "./components/ui/tooltip";
import { loadSettings } from "./lib/api";

const settings = await loadSettings();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user" transition={{ duration: 0.25, ease: [0.2, 0.7, 0.2, 1] }}>
      <TooltipProvider delayDuration={400}>
        <App settings={settings} />
      </TooltipProvider>
    </MotionConfig>
  </StrictMode>,
);
