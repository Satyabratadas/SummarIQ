import { Quote, ScanSearch, Sigma } from "lucide-react";
import { NAMES } from "../lib/compare";
import { type Meaning, type Overview, symbolTable } from "../lib/overview";
import type { Chosen } from "../lib/summary";
import { RichText } from "./RichText";
import { Equations, Hint, Source, StudioTabs } from "./Studio";

export type OverviewTab = "source" | "written" | "symbols";

interface Props {
  data: Overview;
  chosen: { side: number; item: Chosen } | null;
  equation: { side: number; index: number };
  tab: OverviewTab;
  onTab: (tab: OverviewTab) => void;
  onChoose: (side: number, chosen: Chosen) => void;
  onEquation: (side: number, index: number) => void;
}

/** What helps to check two papers that are shown next to each other. */
export function OverviewStudio({ data, chosen, equation, tab, onTab, onChoose, onEquation }: Props) {
  const side = chosen?.side ?? 0;
  return (
    <StudioTabs
      value={tab}
      onChange={onTab}
      tabs={[
        {
          id: "source", title: "Source", icon: <ScanSearch />,
          content: (
            <>
              {chosen && <h3 className="mb-3 text-sm font-semibold">{NAMES[side]}</h3>}
              <Source
                key={side} data={data.summaries[side]!} chosen={chosen?.item ?? null}
                onChoose={(next) => onChoose(side, next)}
              />
            </>
          ),
        },
        {
          id: "written", title: "As written", icon: <Quote />,
          content: (
            <div className="space-y-8">
              {data.summaries.map((summary, i) => (
                <section key={i}>
                  <h3 className="mb-3 text-sm font-semibold">{NAMES[i]}</h3>
                  <Equations
                    data={summary}
                    open={equation.side === i ? equation.index : -1}
                    onOpen={(index) => onEquation(i, index)}
                    onChoose={(next) => onChoose(i, next)}
                  />
                </section>
              ))}
            </div>
          ),
        },
        { id: "symbols", title: "Symbols", icon: <Sigma />, content: <Symbols data={data} /> },
      ]}
    />
  );
}

function Symbols({ data }: { data: Overview }) {
  const { both, only } = symbolTable(data);
  if (!both.length && !only.some((rows) => rows.length)) {
    return <Hint>No symbols were explained, because no key equations were found in these papers.</Hint>;
  }
  return (
    <div className="space-y-8">
      <section>
        <h3 className="text-sm font-semibold">In both papers</h3>
        {both.length > 0 ? (
          <>
            <div className="mt-1"><Hint>The same symbol can stand for different things, so compare the meanings.</Hint></div>
            <ul className="mt-3 divide-y divide-border">
              {both.map((row) => (
                <li key={row.symbol} className="py-3">
                  <Badge symbol={row.symbol} />
                  <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
                    {row.meanings.map((meanings, i) => (
                      <div key={i} className="contents">
                        <dt className="text-muted-foreground">{["First", "Second"][i]}</dt>
                        <dd className="min-w-0"><RichText text={meanings.join("; ")} /></dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
          </>
        ) : <div className="mt-1"><Hint>The key equations of these papers share no symbol.</Hint></div>}
      </section>
      {only.map((rows, i) => rows.length > 0 && (
        <section key={i}>
          <h3 className="text-sm font-semibold">Only in the {["first", "second"][i]} paper</h3>
          <Meanings rows={rows} />
        </section>
      ))}
    </div>
  );
}

function Meanings({ rows }: { rows: Meaning[] }) {
  return (
    <dl className="mt-3 space-y-3 text-sm">
      {rows.map((row) => (
        <div key={row.symbol}>
          <dt><Badge symbol={row.symbol} /></dt>
          <dd className="mt-1 text-muted-foreground"><RichText text={row.meanings.join("; ")} /></dd>
        </div>
      ))}
    </dl>
  );
}

function Badge({ symbol }: { symbol: string }) {
  return <span className="inline-block max-w-full rounded-md bg-muted px-2 py-0.5"><RichText text={symbol} /></span>;
}
