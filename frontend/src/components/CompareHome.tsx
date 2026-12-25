import { ArrowRight } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { arxivId, otherSource } from "../lib/api";
import { CHECKED, PAIRS, READABLE } from "../lib/papers";
import { Headline, Landing } from "./Landing";
import { RichText } from "./RichText";

interface Props {
  onSubmit: (first: string, second: string) => void;
  /** Null when there is no summarizer. */
  onSummarize: (() => void) | null;
  error: string | null;
  initial: [string, string];
}

export function CompareHome({ onSubmit, onSummarize, error, initial }: Props) {
  const [papers, setPapers] = useState(initial);
  const [problem, setProblem] = useState(error);
  const id = useId();
  const refused = problem?.includes("cannot be compared");

  function submit(e: FormEvent) {
    e.preventDefault();
    const [first, second] = papers.map((paper) => arxivId(paper));
    if (!first || !second) {
      const other = papers.map(otherSource).find(Boolean);
      if (other) {
        return setProblem(`Only papers on arXiv can be compared, so ${other === "a DOI" ? "this DOI" : `a link from ${other}`} does not work. Many papers are on arXiv too: search there for the title.`);
      }
      return setProblem("Paste an arXiv link or ID in both boxes, such as arxiv.org/abs/1412.6980 or 1412.6980.");
    }
    onSubmit(first, second);
  }

  return (
    <Landing>
      <div className="mx-auto w-full max-w-3xl px-5 pt-8 pb-12 @xl:px-10 @xl:pt-14">
        <Headline>See what changed in the math.</Headline>
        <p className="mt-5 max-w-xl text-lg text-pretty text-muted-foreground">
          Compare two papers about optimizers, such as Adam and AdamW. SummarIQ lines up their
          equations step by step and shows the proof for each match.
        </p>

        <form
          onSubmit={submit}
          className="mt-8 grid items-end gap-3 rounded-2xl border border-border bg-card p-4 shadow-[0_16px_40px_-28px_var(--primary)] @2xl:grid-cols-[1fr_auto_1fr_auto]"
        >
          {(["First paper", "Second paper"] as const).map((label, i) => (
            <div key={label} className="contents">
              {i === 1 && <ArrowRight aria-hidden className="mb-3.5 hidden text-muted-foreground @2xl:block" size={20} />}
              <div className="min-w-0">
                <label htmlFor={`${id}-${i}`} className="text-sm font-medium">{label}</label>
                <input
                  id={`${id}-${i}`}
                  value={papers[i]}
                  onChange={(e) => {
                    const next: [string, string] = [...papers];
                    next[i] = e.target.value;
                    setPapers(next);
                    setProblem(null);
                  }}
                  placeholder="arXiv link or ID"
                  maxLength={300}
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={Boolean(problem)}
                  aria-describedby={`${id}-problem`}
                  className="mt-1.5 h-12 w-full rounded-xl border border-border bg-muted px-3 text-lg outline-none placeholder:text-muted-foreground focus:border-primary focus:ring-2 focus:ring-primary/40"
                />
              </div>
            </div>
          ))}
          <button
            type="submit"
            className="h-12 rounded-xl bg-primary px-6 font-semibold text-primary-foreground transition-transform active:scale-[0.98]"
          >
            Compare
          </button>
        </form>

        <div id={`${id}-problem`} role="alert" className="mt-4 max-w-3xl empty:hidden">
          {problem && (
            <p className="border-l-2 border-warn pl-4 leading-relaxed whitespace-pre-line">{problem}</p>
          )}
          {refused && onSummarize && (
            <button
              type="button"
              onClick={onSummarize}
              className="mt-3 h-11 rounded-xl border border-border bg-card px-4 text-sm font-medium hover:border-muted-foreground"
            >
              Summarize a paper instead
            </button>
          )}
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted-foreground">Try</span>
          {PAIRS.map(([first, second]) => (
            <button
              key={first + second}
              type="button"
              onClick={() => onSubmit(CHECKED[first]!, CHECKED[second]!)}
              className="flex min-h-10 items-center gap-1.5 rounded-full border border-border bg-card px-3.5 transition-colors hover:border-primary hover:text-primary"
            >
              {first} <ArrowRight size={13} aria-label="to" /> {second}
            </button>
          ))}
        </div>

        <details className="group mt-10 max-w-3xl border-t border-border pt-2">
          <summary className="flex h-11 cursor-pointer items-center font-semibold">Which papers work?</summary>
          <div className="space-y-4 pb-4 leading-relaxed text-muted-foreground">
            <p>
              <strong className="text-foreground">Checked against an answer key:</strong>{" "}
              <PaperLinks papers={CHECKED} />.
            </p>
            <p>
              <strong className="text-foreground">Can be read, but checked less closely:</strong>{" "}
              <PaperLinks papers={READABLE} />.
            </p>
            <p>
              <strong className="text-foreground">Other papers:</strong>{" "}
              <RichText text={String.raw`many cannot be read yet, and then you get the reason instead of a guess. It works best when a paper has one algorithm of its own, written as equations that start with the gradient, such as $g_t = \nabla f(\theta_{t-1})$, and end with the update of the parameters.`} />
            </p>
          </div>
        </details>
      </div>
    </Landing>
  );
}

function PaperLinks({ papers }: { papers: Record<string, string> }) {
  return Object.entries(papers).map(([name, paper], i) => (
    <span key={name}>
      {i > 0 && ", "}
      <a
        href={`https://arxiv.org/abs/${paper}`}
        target="_blank"
        rel="noreferrer"
        className="underline underline-offset-2 hover:text-foreground"
      >
        {name}
      </a>
    </span>
  ));
}
