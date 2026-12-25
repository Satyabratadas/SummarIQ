import { ChevronDown, Quote, Sigma } from "lucide-react";
import { type Comparison, formula, NAMES, place, type Side, type SymbolRow } from "../lib/compare";
import { Formula, RichText } from "./RichText";
import { Hint, StudioTabs } from "./Studio";

export type CompareTab = "written" | "symbols";

interface Props {
  data: Comparison;
  step: number;
  tab: CompareTab;
  onTab: (tab: CompareTab) => void;
}

export function CompareStudio({ data, step, tab, onTab }: Props) {
  const shown = data.steps[step];
  return (
    <StudioTabs
      value={tab}
      onChange={onTab}
      tabs={[
        {
          id: "written", title: "As written", icon: <Quote />,
          content: shown ? (
            <div className="space-y-8" aria-live="polite">
              {[shown.first, shown.second].map((side, i) => (
                <section key={i}>
                  <h3 className="text-sm font-semibold">{NAMES[i]}</h3>
                  {side ? <Written side={side} /> : <Hint>This paper has no such step.</Hint>}
                </section>
              ))}
            </div>
          ) : <Hint>Choose a step to see its equation as the papers write it.</Hint>,
        },
        {
          id: "symbols", title: "Symbols", icon: <Sigma />,
          content: (
            <>
              <Hint>Open a symbol to see where each paper explains it.</Hint>
              <div className="mt-3 divide-y divide-border">
                {data.symbols.map((row, i) => <SymbolMatch key={i} row={row} />)}
              </div>
            </>
          ),
        },
      ]}
    />
  );
}

function Written({ side }: { side: Side }) {
  return (
    <>
      <p className="text-sm text-muted-foreground"><RichText text={place(side)} /></p>
      <div className="mt-3 rounded-xl border border-border bg-muted px-4 py-3"><Formula latex={side.original} /></div>
      {side.skipped.map((skipped, i) => (
        <p key={i} className="mt-2 text-sm leading-relaxed text-muted-foreground">
          Next to it stands <RichText text={formula(skipped)} />, which is not a full equation and was left out.
        </p>
      ))}
    </>
  );
}

function SymbolMatch({ row }: { row: SymbolRow }) {
  const sides = [row.first, row.second] as const;
  const symbols = [...new Set(sides.flatMap((side) => (side ? [formula(side.symbol)] : [])))];
  return (
    <details className="group">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-3 [&::-webkit-details-marker]:hidden">
        <span className="flex-1 text-lg"><RichText text={symbols.join(" → ")} /></span>
        <span className={`text-sm ${row.status === "same" ? "text-muted-foreground" : "font-medium text-warn"}`}>
          {row.status.charAt(0).toUpperCase() + row.status.slice(1)}
        </span>
        <ChevronDown size={16} aria-hidden className="shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
      </summary>
      <div className="pb-5 text-sm">
        <p className="leading-relaxed">{row.reason}</p>
        {sides.map((side, i) => side?.quote && (
          <div key={i} className="mt-4">
            <p className="font-semibold">{NAMES[i]}</p>
            <p className="text-muted-foreground"><RichText text={place(side)} /></p>
            <blockquote className="formula mt-1.5 font-paper text-base leading-relaxed break-words">
              <RichText text={side.quote} />
            </blockquote>
          </div>
        ))}
      </div>
    </details>
  );
}
