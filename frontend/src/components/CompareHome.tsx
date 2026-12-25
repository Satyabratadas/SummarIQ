import { ArrowRight } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { arxivId } from "../lib/api";
import { CHECKED, PAIRS, READABLE } from "../lib/papers";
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
      return setProblem("Paste an arXiv link in both boxes, such as arxiv.org/abs/1412.6980.");
    }
    onSubmit(first, second);
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-5 pt-8 pb-16 sm:px-8 lg:pt-14">
      <h1 className="max-w-3xl font-paper text-[clamp(2.4rem,6vw,4rem)] leading-[1.05] font-semibold tracking-tight text-balance">
        See what changed in the math.
      </h1>
      <p className="mt-5 max-w-xl text-lg text-pretty text-soft">
        Compare two papers about optimizers, such as Adam and AdamW. SummarIQ lines up their
        equations step by step and shows the proof for each match.
      </p>

      <form
        onSubmit={submit}
        className="mt-8 grid items-end gap-3 rounded-2xl border border-line bg-sheet p-4 shadow-[0_12px_32px_-20px_rgb(16_24_48/0.45)] md:grid-cols-[1fr_auto_1fr_auto]"
      >
        {(["First paper", "Second paper"] as const).map((label, i) => (
          <div key={label} className="contents">
            {i === 1 && <ArrowRight aria-hidden className="mb-3.5 hidden text-soft md:block" size={20} />}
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
                placeholder="arXiv link"
                maxLength={300}
                autoComplete="off"
                spellCheck={false}
                aria-invalid={Boolean(problem)}
                aria-describedby={`${id}-problem`}
                className="mt-1.5 h-12 w-full rounded-xl border border-line bg-page px-3 text-lg outline-none placeholder:text-soft focus:border-accent focus:ring-2 focus:ring-accent/40"
              />
            </div>
          </div>
        ))}
        <button
          type="submit"
          className="h-12 rounded-xl bg-accent px-6 font-semibold text-on-accent transition-transform active:scale-[0.98]"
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
            className="mt-3 h-11 rounded-xl border border-line bg-sheet px-4 text-sm font-medium hover:border-soft"
          >
            Summarize a paper instead
          </button>
        )}
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-soft">Try</span>
        {PAIRS.map(([first, second]) => (
          <button
            key={first + second}
            type="button"
            onClick={() => onSubmit(CHECKED[first]!, CHECKED[second]!)}
            className="flex min-h-10 items-center gap-1.5 rounded-full border border-line bg-sheet px-3.5 transition-colors hover:border-accent hover:text-accent"
          >
            {first} <ArrowRight size={13} aria-label="to" /> {second}
          </button>
        ))}
      </div>

      <details className="group mt-10 max-w-3xl border-t border-line pt-2">
        <summary className="flex h-11 cursor-pointer items-center font-semibold">Which papers work?</summary>
        <div className="space-y-4 pb-4 leading-relaxed text-soft">
          <p>
            <strong className="text-ink">Checked against an answer key:</strong>{" "}
            <PaperLinks papers={CHECKED} />.
          </p>
          <p>
            <strong className="text-ink">Can be read, but checked less closely:</strong>{" "}
            <PaperLinks papers={READABLE} />.
          </p>
          <p>
            <strong className="text-ink">Other papers:</strong>{" "}
            <RichText text={String.raw`many cannot be read yet, and then you get the reason instead of a guess. It works best when a paper has one algorithm of its own, written as equations that start with the gradient, such as $g_t = \nabla f(\theta_{t-1})$, and end with the update of the parameters.`} />
          </p>
        </div>
      </details>
    </main>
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
        className="underline underline-offset-2 hover:text-ink"
      >
        {name}
      </a>
    </span>
  ));
}
