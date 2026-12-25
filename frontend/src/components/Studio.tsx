import { Quote, ScanSearch, Sigma, TriangleAlert } from "lucide-react";
import { motion } from "motion/react";
import type { CSSProperties, ReactNode } from "react";
import { type Summary, toClaims } from "../lib/api";
import { allClaims, type Chosen, noEquations, placeNote } from "../lib/summary";
import { Proof } from "./Proof";
import SpotlightCard from "./react-bits/SpotlightCard";
import { Formula, RichText } from "./RichText";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

export type StudioTab = "source" | "equations" | "xray";

interface Props {
  data: Summary;
  chosen: Chosen | null;
  equation: number;
  tab: StudioTab;
  onTab: (tab: StudioTab) => void;
  onChoose: (chosen: Chosen) => void;
  onEquation: (index: number) => void;
}

/** Everything that helps to check and understand the summary next to it. */
export function Studio({ data, chosen, equation, tab, onTab, onChoose, onEquation }: Props) {
  return (
    <StudioTabs
      value={tab}
      onChange={onTab}
      tabs={[
        { id: "source", title: "Source", icon: <Quote />, content: <Source data={data} chosen={chosen} onChoose={onChoose} /> },
        {
          id: "equations", title: "Equations", icon: <Sigma />,
          content: <Equations data={data} open={equation} onOpen={onEquation} onChoose={onChoose} />,
        },
        { id: "xray", title: "X-ray", icon: <ScanSearch />, content: <XRay onOpen={() => onTab("equations")} /> },
      ]}
    />
  );
}

interface TabsProps<T extends string> {
  value: T;
  onChange: (tab: T) => void;
  tabs: { id: T; title: string; icon: ReactNode; content: ReactNode }[];
}

export function StudioTabs<T extends string>({ value, onChange, tabs }: TabsProps<T>) {
  return (
    <Tabs value={value} onValueChange={(next) => onChange(next as T)} className="flex h-full flex-col">
      <TabsList className="mx-4 shrink-0">
        {tabs.map((tab) => (
          <TabsTrigger key={tab.id} value={tab.id}>{tab.icon} {tab.title}</TabsTrigger>
        ))}
      </TabsList>
      {tabs.map((tab) => (
        <TabsContent key={tab.id} value={tab.id} className="scroll min-h-0 flex-1 px-5 pt-5 pb-10">
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>{tab.content}</motion.div>
        </TabsContent>
      ))}
    </Tabs>
  );
}

export function Source({ data, chosen, onChoose }: Pick<Props, "data" | "chosen" | "onChoose">) {
  const passages = data.passages ?? {};
  if (!Object.keys(passages).length) return <Hint>This summary was made without sources, so there is nothing to check it against.</Hint>;
  const doubtful = allClaims(data).filter(({ claim }) => claim.warning);
  return (
    <>
      {chosen ? (
        <div aria-live="polite">
          <p className="mb-5 line-clamp-3 border-l-4 border-marker pl-3 text-sm leading-relaxed text-muted-foreground">
            <RichText text={chosen.claim.text} />
          </p>
          <Proof claim={chosen.claim} id={chosen.id} passages={passages} />
        </div>
      ) : (
        <Hint>Choose a sentence of the summary to see the passage it came from.</Hint>
      )}
      {doubtful.length > 0 && (
        <section id="doubtful" className="mt-8 border-t border-border pt-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-warn">
            <TriangleAlert size={15} aria-hidden /> To check yourself
          </h3>
          <ul className="-mx-2 mt-2">
            {doubtful.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onChoose(item)}
                  aria-pressed={item.id === chosen?.id}
                  className="w-full rounded-lg px-2 py-2 text-left text-sm leading-snug hover:bg-muted aria-pressed:bg-accent"
                >
                  <RichText text={item.claim.text} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function Equations({ data, open, onOpen, onChoose }: {
  data: Summary;
  open: number;
  onOpen: (index: number) => void;
  onChoose: (chosen: Chosen) => void;
}) {
  const equations = data.important_equations ?? [];
  if (!equations.length) {
    return <Hint>{noEquations(data)}</Hint>;
  }
  return (
    <ol className="space-y-3">
      {equations.map((equation, i) => {
        const active = i === open;
        const claims = toClaims(equation.explanation);
        return (
          <li key={i} className={`rounded-xl border transition-colors ${active ? "border-primary" : "border-border"}`}>
            {/* The formula scrolls sideways, so the button stands above it. */}
            <button
              type="button"
              aria-expanded={active}
              onClick={() => onOpen(active ? -1 : i)}
              className="flex w-full items-center justify-between rounded-t-xl px-4 pt-3 pb-1 text-left text-sm font-semibold"
            >
              Equation {i + 1}
              <span className="font-normal text-primary">{active ? "Close" : "Explain"}</span>
            </button>
            <div className="px-4 pb-3 text-[0.92em]"><Formula latex={equation.latex} /></div>
            {equation.place && <p className="px-4 pb-3 text-xs leading-relaxed text-muted-foreground">{placeNote(equation.place)}</p>}
            {active && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="border-t border-border px-4 py-4">
                {claims.map((claim, j) => (
                  <p key={j} className="mb-2 text-sm leading-relaxed">
                    <RichText text={claim.text} />{" "}
                    {claim.sources.length > 0 && (
                      <button
                        type="button"
                        onClick={() => onChoose({ id: `equation-${i}-${j}`, claim })}
                        className="font-medium text-primary underline underline-offset-2"
                      >
                        See the source
                      </button>
                    )}
                  </p>
                ))}
                {equation.symbols && equation.symbols.length > 0 && (
                  <dl className="mt-3 grid grid-cols-[auto_1fr] items-baseline gap-x-4 gap-y-2.5 text-sm">
                    {equation.symbols.map((row, j) => (
                      <div key={j} className="contents">
                        <dt className="rounded-md bg-muted px-2 py-0.5 text-center"><RichText text={row.symbol} /></dt>
                        <dd className="min-w-0 text-muted-foreground"><RichText text={row.meaning} /></dd>
                      </div>
                    ))}
                  </dl>
                )}
              </motion.div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function XRay({ onOpen }: { onOpen: () => void }) {
  return (
    <Feature>
      <p className="inline-block rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-foreground">Planned</p>
      <h3 className="mt-3 text-lg font-semibold">Equation X-ray</h3>
      <p className="mt-2 text-sm leading-relaxed text-pretty text-muted-foreground">
        Click a symbol inside an equation to see what it means and where the paper defines it. This does not
        work yet. Until then, the Equations tab lists the symbols of each key equation.
      </p>
      <button type="button" onClick={onOpen} className="mt-3 h-11 text-sm font-medium text-primary underline underline-offset-2">
        Go to the equations
      </button>
    </Feature>
  );
}

/** Before a paper is open. */
export function EmptyStudio({ compare }: { compare: boolean }) {
  const tools = compare
    ? [
        [Quote, "As written", "The equations as they stand in both papers."],
        [Sigma, "Symbols", "What the symbols mean in each paper, and which ones both use."],
      ] as const
    : [
        [Quote, "Source", "The passage behind each sentence, with the closest part marked."],
        [Sigma, "Equations", "The key equations, with the meaning of their symbols."],
      ] as const;
  return (
    <div className="scroll h-full px-5 pt-2 pb-8">
      <p className="text-sm leading-relaxed text-pretty text-muted-foreground">
        {compare ? "After you compare two papers, you find this here:" : "After you open a paper, you find this here:"}
      </p>
      <ul className="mt-5 space-y-5">
        {tools.map(([Icon, name, text]) => (
          // Plain text on purpose: a card here looks like a button that does nothing.
          <li key={name} className="flex gap-3.5">
            <Icon size={18} className="mt-0.5 shrink-0 text-muted-foreground" aria-hidden />
            <div>
              <h3 className="text-sm font-semibold">{name}</h3>
              <p className="mt-0.5 text-sm leading-relaxed text-muted-foreground">{text}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Describes one tool of the studio. A soft light follows the pointer. */
function Feature({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <SpotlightCard
      className={`rounded-xl p-4 ${className}`}
      spotlightColor="var(--cyan)"
      intensity={0.14}
      spotlightSize={180}
      proximity={0}
      flare={false}
      style={{
        "--spotlight-card-surface": "var(--muted)",
        "--spotlight-card-border": "var(--border)",
        "--spotlight-card-shadow": "none",
      } as CSSProperties}
    >
      {children}
    </SpotlightCard>
  );
}

export function Hint({ children }: { children: ReactNode }) {
  return <p className="text-sm leading-relaxed text-pretty text-muted-foreground">{children}</p>;
}
