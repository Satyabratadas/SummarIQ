import { ArrowUpRight, FileText, Sigma } from "lucide-react";
import { toClaims } from "../lib/api";
import { NAMES } from "../lib/compare";
import { aspects, claimsOf, type Overview } from "../lib/overview";
import { type Chosen, noEquations, placeNote, readNotes } from "../lib/summary";
import { CopyLink } from "./CopyLink";
import { Reveal } from "./Reveal";
import { Formula, RichText } from "./RichText";
import { ClaimList } from "./SummaryView";
import { Button } from "./ui/button";

interface Props {
  data: Overview;
  /** The statement whose source is shown, and the paper it is about. */
  chosen: { side: number; id: string } | null;
  onChoose: (side: number, chosen: Chosen) => void;
  onEquation: (side: number, index: number) => void;
  /** Opens the whole summary of one of the papers. */
  onOpen: (side: number) => void;
}

/** What two papers say about the same things, next to each other. */
export function OverviewView({ data, chosen, onChoose, onEquation, onOpen }: Props) {
  const traced = data.summaries.some((summary) => Object.keys(summary.passages ?? {}).length > 0);
  const anyEquation = data.summaries.some((summary) => summary.important_equations?.length);
  return (
    <article className="mx-auto w-full max-w-5xl px-5 pt-7 pb-24 @xl:px-8 @xl:pt-9">
      <h1 className="sr-only">Two papers side by side</h1>
      <Reveal>
        <header id="overview">
          <div className="grid gap-x-10 gap-y-6 @2xl:grid-cols-2">
            {data.papers.map((paper, side) => (
              <div key={side} className="min-w-0">
                <p className="text-sm text-muted-foreground">{NAMES[side]}</p>
                <h2 className="mt-1 font-paper text-xl leading-snug font-semibold text-balance">
                  <RichText text={paper.title} />
                </h2>
                {paper.file && <p className="mt-1 text-sm break-words text-muted-foreground">Your file: {paper.file}</p>}
                {readNotes(data.summaries[side]!).map((note) => (
                  <p key={note} className="mt-1 text-sm text-muted-foreground">{note}</p>
                ))}
                <div className="mt-2 -ml-3 flex flex-wrap">
                  <Button variant="ghost" className="px-3" onClick={() => onOpen(side)}><FileText /> Full summary</Button>
                  {paper.url && (
                    <Button variant="ghost" className="px-3" asChild>
                      <a href={paper.url} target="_blank" rel="noreferrer">Open on arXiv <ArrowUpRight /></a>
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {!data.papers.some((paper) => paper.file) && <div className="mt-4"><CopyLink /></div>}
        </header>

        <section className="mt-8 rounded-2xl bg-accent px-5 py-5 text-accent-foreground">
          <h2 className="font-paper text-2xl font-semibold">Side by side</h2>
          <p className="mt-2 leading-relaxed text-foreground">
            This shows what each paper says about the same things. A language model wrote it from each paper on
            its own, so it does not judge which paper is better.
            {traced && " Choose any sentence to see where it comes from."}
          </p>
          <details className="mt-2">
            <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium underline underline-offset-2">
              Why are the equations not compared step by step?
            </summary>
            <p className="text-sm leading-relaxed text-foreground">
              That works for two papers that each describe an optimizer, such as Adam and AdamW, because their
              steps can be lined up.
            </p>
            <p className="mt-2 text-sm leading-relaxed whitespace-pre-line text-foreground">{data.reason}</p>
          </details>
        </section>
      </Reveal>

      <Reveal order={2} still>
        {aspects(data).map(({ id, title }) => (
          <Aspect key={id} id={`aspect-${id}`} title={title}>
            {(side) => {
              const summary = data.summaries[side]!;
              const claims = toClaims(claimsOf(summary, id));
              if (!claims.length) return <p className="py-2 text-muted-foreground">Nothing was found in the text.</p>;
              return (
                <ClaimList
                  claims={claims}
                  name={id}
                  prefix={`${side}-`}
                  large={false}
                  traced={Object.keys(summary.passages ?? {}).length > 0}
                  chosen={chosen?.side === side ? chosen.id : undefined}
                  onChoose={(next) => onChoose(side, next)}
                />
              );
            }}
          </Aspect>
        ))}

        {anyEquation && (
          <Aspect id="aspect-equations" title="Key equations">
            {(side) => {
              const summary = data.summaries[side]!;
              const equations = summary.important_equations ?? [];
              if (!equations.length) return <p className="py-2 text-muted-foreground">{noEquations(summary)}</p>;
              return (
                <div className="space-y-6">
                  {equations.map((equation, i) => (
                    <div key={i}>
                      <div className="rounded-xl border border-border bg-muted px-4 py-3"><Formula latex={equation.latex} /></div>
                      {equation.place && <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{placeNote(equation.place)}</p>}
                      {toClaims(equation.explanation).map((claim, j) => (
                        <p key={j} className="mt-2 leading-relaxed text-pretty"><RichText text={claim.text} /></p>
                      ))}
                      {equation.symbols && equation.symbols.length > 0 && (
                        <Button variant="ghost" className="-ml-2 px-3 text-primary" onClick={() => onEquation(side, i)}>
                          <Sigma /> Explain the symbols
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              );
            }}
          </Aspect>
        )}
      </Reveal>
    </article>
  );
}

function Aspect({ id, title, children }: { id: string; title: string; children: (side: number) => React.ReactNode }) {
  return (
    <section id={id} className="mt-10 scroll-mt-6 border-t border-border pt-6">
      <h2 className="mb-3 font-paper text-2xl font-semibold">{title}</h2>
      <div className="grid gap-x-10 gap-y-6 @2xl:grid-cols-2">
        {NAMES.map((name, side) => (
          <div key={name} className="min-w-0">
            <h3 className="mb-1.5 text-sm text-muted-foreground">{name}</h3>
            {children(side)}
          </div>
        ))}
      </div>
    </section>
  );
}
