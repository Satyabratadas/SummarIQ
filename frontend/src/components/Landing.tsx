import { type ComponentType, lazy, type ReactNode, Suspense, useEffect, useState } from "react";
import type { Settings } from "../lib/api";
import { useDark, useMedia } from "../lib/hooks";
import type { AuroraProps } from "./react-bits/Aurora";
import BlurText from "./react-bits/BlurText";

// Loaded only where it is shown. Without it, the still colors behind it stay.
const Aurora = lazy<ComponentType<AuroraProps>>(() =>
  import("./react-bits/Aurora").catch(() => ({ default: () => null })),
);

const DRIFT_SECONDS = 12;

/** The page before a paper is open, with soft colors at the top. */
export function Landing({ settings, children }: { settings: Settings; children: ReactNode }) {
  return (
    <div className="relative isolate min-h-full">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-96 overflow-hidden rounded-t-2xl mask-b-from-20%"
      >
        <div className="landing-colors absolute inset-0" />
        <Lights />
      </div>
      {children}
      <SmallPrint settings={settings} />
    </div>
  );
}

/** What the terms of Gemini and the list of countries ask for. */
function SmallPrint({ settings }: { settings: Settings }) {
  if (!settings.uses_google && !settings.checks_country) return null;
  return (
    <footer className="mx-auto flex w-full max-w-6xl flex-wrap gap-x-6 gap-y-1 px-5 pb-8 text-sm text-muted-foreground @xl:px-10">
      <p>SummarIQ is for people aged 18 or older.</p>
      {settings.checks_country && (
        <p>
          <a href="https://db-ip.com" target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
            IP Geolocation by DB-IP
          </a>
        </p>
      )}
    </footer>
  );
}

/** Moving light on larger screens. It comes to rest, so that nothing moves while someone reads. */
function Lights() {
  const wide = useMedia("(min-width: 1024px)");
  const calm = useMedia("(prefers-reduced-motion: reduce)");
  const dark = useDark();
  const [state, setState] = useState<"waiting" | "moving" | "resting">("waiting");
  const wanted = wide && !calm;

  useEffect(() => {
    if (!wanted) return setState("waiting");
    const start = setTimeout(() => setState("moving"), 300); // the text comes first
    const rest = setTimeout(() => setState("resting"), DRIFT_SECONDS * 1000);
    return () => {
      clearTimeout(start);
      clearTimeout(rest);
    };
  }, [wanted]);

  if (!wanted || state === "waiting") return null;
  return (
    <Suspense fallback={null}>
      <Aurora
        colorStops={dark ? ["#6246d6", "#22a6c4", "#8b6cff"] : ["#a996ff", "#7fd6ea", "#b7a6ff"]}
        lightMode={!dark}
        opacity={dark ? 0.4 : 0.55}
        height={0.35}
        speed={0.6}
        dpr={1}
        mouseInteraction={false}
        paused={state === "resting"}
        className="absolute inset-0"
      />
    </Suspense>
  );
}

export function Headline({ children }: { children: string }) {
  const calm = useMedia("(prefers-reduced-motion: reduce)");
  return (
    <h1 className="max-w-3xl font-paper text-4xl leading-[1.05] font-semibold tracking-tight text-balance @xl:text-5xl">
      {calm ? children : (
        <BlurText text={children} trigger="load" delay={45} stepDuration={0.25} blur={6} distance={10} />
      )}
    </h1>
  );
}
