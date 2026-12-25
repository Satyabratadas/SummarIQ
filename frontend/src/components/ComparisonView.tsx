import { ArrowUpRight, Quote, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { CHANGES, type ComparedPaper, type Comparison, formula, groups, NAMES, notation, type Step, verdict } from "../lib/compare";
import { CopyLink } from "./CopyLink";
import { Reveal } from "./Reveal";
import { Formula, RichText } from "./RichText";
import { Button } from "./ui/button";

interface Props {
  data: Comparison;
  /** Number of the step whose originals are shown, if any. */
  chosen: number | undefined;
  onChoose: (step: number) => void;
}

export function ComparisonView({ data, chosen, onChoose }: Props) {
  const [short, long] = verdict(data.check);
  const colored = data.steps.some((step) => step.first?.marked || step.second?.marked);
  return (
    <article className="mx-auto w-full max-w-4xl px-5 pt-7 pb-24 @xl:px-8 @xl:pt-9">
      <h1 className="sr-only">Comparison of two papers</h1>
      <Reveal>
        <header id="overview">
          <div className="grid gap-x-8 gap-y-5 @2xl:grid-cols-2">
            {data.papers.map((paper, i) => <Paper key={i} paper={paper} name={NAMES[i]!} />)}
          </div>
          {!data.papers.some((paper) => paper.file) && <div className="mt-5"><CopyLink /></div>}
        </header>

        <section className="mt-8 rounded-2xl bg-accent px-5 py-5 text-accent-foreground">
          <h2 className="font-paper text-2xl font-semibold"><RichText text={short} /></h2>
          {long && <p className="mt-2 leading-relaxed text-foreground"><RichText text={long} /></p>}
        </section>
      </Reveal>

      <Reveal order={2} still>
        {data.notation.length > 0 && (
          <p className="mt-6 text-sm leading-relaxed text-muted-foreground">
            Both papers are shown with the symbols of the first. From the second paper,{" "}
            <RichText text={`${data.notation.map(notation).join(", ")}.`} />
          </p>
        )}
        {colored && (
          <p className="mt-6 flex flex-wrap gap-x-5 text-sm text-muted-foreground">
            <Key color="#2da44e">New in the second paper</Key>
            <Key color="#e5534b">Gone from the first paper</Key>
          </p>
        )}

        {groups(data).map(({ id, title, steps }) => (
          <section key={id} id={id} className="mt-10 scroll-mt-6">
            <h2 className="mb-4 font-paper text-2xl font-semibold">{title}</h2>
            <div className="space-y-4">
              {steps.map(({ step, number }) => (
                <StepCard key={number} step={step} active={number === chosen} onChoose={() => onChoose(number)} />
              ))}
            </div>
          </section>
        ))}
      </Reveal>
    </article>
  );
}

function Paper({ paper, name }: { paper: ComparedPaper; name: string }) {
  return (
    <div className="min-w-0">
      <p className="text-sm text-muted-foreground">{name}</p>
      <h2 className="mt-1 font-paper text-xl leading-snug font-semibold text-balance">
        {paper.url ? (
          <a href={paper.url} target="_blank" rel="noreferrer" className="hover:text-primary">
            <RichText text={paper.title} />{" "}
            <ArrowUpRight size={16} className="inline text-muted-foreground" aria-label="on arXiv" />
          </a>
        ) : <RichText text={paper.title} />}
      </h2>
      {paper.file && <p className="mt-1 text-sm break-words text-muted-foreground">Your file: {paper.file}</p>}
      {paper.by_model ? (
        <p className="mt-1 border-l-2 border-warn pl-3 text-sm leading-relaxed">
          A language model copied the equations from images of your PDF. Check them against it before
          you rely on a difference.
        </p>
      ) : paper.source_type === "pdf" && (
        <p className="mt-1 text-sm text-muted-foreground">Read from the PDF, because arXiv has no LaTeX source to use.</p>
      )}
    </div>
  );
}

function Key({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span className="flex items-center gap-2">
      <span aria-hidden className="size-2.5 rounded-full" style={{ background: color }} />
      {children}
    </span>
  );
}

function StepCard({ step, active, onChoose }: { step: Step; active: boolean; onChoose: () => void }) {
  return (
    <article className={`rounded-xl border transition-colors ${active ? "border-primary" : "border-border"}`}>
      <div className="grid divide-border @max-2xl:divide-y @2xl:grid-cols-2 @2xl:divide-x">
        {[step.first, step.second].map((side, i) => (
          <div key={i} className="min-w-0 px-5 py-4">
            <p className="mb-1 text-xs text-muted-foreground">{NAMES[i]}</p>
            {side
              ? <Formula latex={side.marked ?? side.latex} />
              : <p className="py-2 text-sm text-muted-foreground">No such step</p>}
          </div>
        ))}
      </div>
      {step.changes.length > 0 && (
        <ul className="space-y-1.5 border-t border-border px-5 py-4 text-[0.9375rem]">
          {step.changes.map((change, i) => (
            <li key={i} className="formula leading-loose">
              <strong className="font-semibold">{CHANGES[change.change]}:</strong> <RichText text={formula(change.latex)} />
              {change.where && (
                <>
                  {change.change.startsWith("index") ? " instead of " : " in "}
                  <RichText text={formula(change.where)} />
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {step.status === "not sure" && (
        <p className="flex gap-2 border-t border-border px-5 py-4 text-[0.9375rem] text-warn">
          <TriangleAlert size={17} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            {step.unsure.length > 0
              ? <>Nothing proves that these mean the same in both papers: <RichText text={step.unsure.map(formula).join(", ")} />.</>
              : "This step could not be read well enough to compare it."}
          </span>
        </p>
      )}
      <div className="border-t border-border p-1.5">
        <Button variant="ghost" className="px-3" aria-pressed={active} onClick={onChoose}>
          <Quote /> As written in the papers
        </Button>
      </div>
    </article>
  );
}
