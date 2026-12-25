import { ArrowRight, FileText, Upload, X } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { arxivId, fileProblem, otherSource, type Settings } from "../lib/api";
import { CHECKED, PAIRS, READABLE } from "../lib/papers";
import { Headline, Landing } from "./Landing";
import { RichText } from "./RichText";

interface Props {
  onSubmit: (first: string | File, second: string | File) => void;
  error: string | null;
  initial: [string | File, string | File];
  settings: Settings;
}

export function CompareHome({ onSubmit, error, initial, settings }: Props) {
  // Without a summarizer, only the equations of optimizers can be compared.
  const { summarizer, max_upload_mb: maxUploadMb, uses_google: usesGoogle } = settings;
  const [papers, setPapers] = useState(initial);
  const [problem, setProblem] = useState(error);
  const id = useId();
  const files = papers.filter((paper) => typeof paper !== "string");
  const hasPdf = files.some((file) => /\.pdf$/i.test(file.name));

  function set(i: number, paper: string | File) {
    const next: [string | File, string | File] = [...papers];
    next[i] = paper;
    setPapers(next);
    setProblem(null);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    const [first, second] = papers.map((paper) => typeof paper === "string" ? arxivId(paper) : paper);
    if (!first || !second) {
      const other = papers.map((paper) => typeof paper === "string" && otherSource(paper)).find(Boolean);
      if (other) {
        return setProblem(`Only arXiv links can be opened, so ${other === "a DOI" ? "this DOI" : `a link from ${other}`} does not work. Download the PDF and upload it here.`);
      }
      return setProblem("Give each box an arXiv link or ID, such as 1412.6980, or upload a file.");
    }
    const bytes = [first, second].reduce((sum, paper) => sum + (typeof paper === "string" ? 0 : paper.size), 0);
    if (bytes > maxUploadMb * 1024 * 1024) {
      return setProblem(`Together, the files can be at most ${maxUploadMb} MB.`);
    }
    onSubmit(first, second);
  }

  return (
    <Landing settings={settings}>
      <div className="mx-auto w-full max-w-3xl px-5 pt-8 pb-12 @xl:px-10 @xl:pt-14">
        <Headline>{summarizer ? "Compare any two papers." : "See what changed in the math."}</Headline>
        <p className="mt-5 max-w-xl text-lg text-pretty text-muted-foreground">
          {summarizer
            ? "See their problems, methods, results, equations and symbols side by side, each with its source. For two optimizers, such as Adam and AdamW, the equations are also lined up step by step."
            : "Compare two papers about optimizers, such as Adam and AdamW. SummarIQ lines up their equations step by step and shows the proof for each match."}
        </p>
        {settings.country_blocked && (
          <p className="mt-4 max-w-xl border-l-2 border-warn pl-4 text-pretty">
            Summaries, PDF files and comparing any two papers use an AI service that is not available in
            your country yet. Comparing optimizers from arXiv links or LaTeX files works.
          </p>
        )}

        <form
          onSubmit={submit}
          className="mt-8 grid items-end gap-3 rounded-2xl border border-border bg-card p-4 shadow-[0_16px_40px_-28px_var(--primary)] @2xl:grid-cols-[1fr_auto_1fr_auto]"
        >
          {(["First paper", "Second paper"] as const).map((label, i) => (
            <div key={label} className="contents">
              {i === 1 && <ArrowRight aria-hidden className="mb-3.5 hidden text-muted-foreground @2xl:block" size={20} />}
              <div className="min-w-0">
                <label htmlFor={`${id}-${i}`} className="text-sm font-medium">{label}</label>
                <PaperBox
                  id={`${id}-${i}`}
                  label={label}
                  paper={papers[i]!}
                  invalid={Boolean(problem)}
                  describedBy={`${id}-problem`}
                  onChange={(paper) => set(i, paper)}
                  onFile={(file) => {
                    const wrong = fileProblem(file, maxUploadMb);
                    if (wrong) return setProblem(wrong);
                    set(i, file);
                  }}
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

        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted-foreground">
          Not on arXiv? Upload the {!settings.country_blocked && "PDF or "}LaTeX file.{" "}
          {hasPdf && "A language model copies the equations of a PDF, so check them. "}
          {(hasPdf || (files.length > 0 && summarizer)) && (
            <>
              <strong className="font-medium text-foreground">Privacy:</strong> the text of your file
              {hasPdf && " and images of its pages"} can go to{" "}
              {usesGoogle ? "Google Gemini, which may use them to improve its products" : "an external AI service"}.
              SummarIQ keeps the result, not your file, for about 90 days. Do not upload unpublished or
              confidential work.
            </>
          )}
        </p>

        <div id={`${id}-problem`} role="alert" className="mt-4 max-w-3xl empty:hidden">
          {problem && (
            <p className="border-l-2 border-warn pl-4 leading-relaxed whitespace-pre-line">{problem}</p>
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
            {summarizer && (
              <p>
                <strong className="text-foreground">Any two papers</strong> can be shown side by side. The
                lists below are about the comparison of equations step by step, which is for optimizers.
              </p>
            )}
            <p>
              <strong className="text-foreground">Checked against an answer key:</strong>{" "}
              <PaperLinks papers={CHECKED} />.
            </p>
            <p>
              <strong className="text-foreground">Can be read, but checked less closely:</strong>{" "}
              <PaperLinks papers={READABLE} />.
            </p>
            <p>
              <strong className="text-foreground">Other optimizers:</strong>{" "}
              <RichText text={String.raw`many cannot be lined up yet, and then you get the reason instead of a guess. It works best when a paper has one algorithm of its own, written as equations that start with the gradient, such as $g_t = \nabla f(\theta_{t-1})$, and end with the update of the parameters.`} />
            </p>
          </div>
        </details>
      </div>
    </Landing>
  );
}

interface BoxProps {
  id: string;
  label: string;
  paper: string | File;
  invalid: boolean;
  describedBy: string;
  onChange: (paper: string) => void;
  onFile: (file: File) => void;
}

function PaperBox({ id, label, paper, invalid, describedBy, onChange, onFile }: BoxProps) {
  const frame = "mt-1.5 flex h-12 items-center rounded-xl border border-border bg-muted focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/40";
  const button = "grid size-11 shrink-0 cursor-pointer place-items-center rounded-lg text-muted-foreground hover:text-foreground";
  if (typeof paper !== "string") {
    return (
      <div className={frame}>
        <FileText aria-hidden size={18} className="ml-3 shrink-0 text-primary" />
        <span id={id} className="min-w-0 flex-1 truncate px-2">{paper.name}</span>
        <button type="button" onClick={() => onChange("")} aria-label={`Remove the file of the ${label.toLowerCase()}`} className={button}>
          <X size={18} />
        </button>
      </div>
    );
  }
  return (
    <div className={frame}>
      <input
        id={id}
        value={paper}
        onChange={(e) => onChange(e.target.value)}
        placeholder="arXiv link or ID"
        maxLength={300}
        autoComplete="off"
        spellCheck={false}
        aria-invalid={invalid}
        aria-describedby={describedBy}
        className="h-full min-w-0 flex-1 bg-transparent pl-3 text-lg outline-none placeholder:text-muted-foreground"
      />
      <label className={button} title="Upload a PDF or LaTeX file">
        <Upload aria-hidden size={18} />
        <span className="sr-only">Upload a file for the {label.toLowerCase()}</span>
        <input
          type="file"
          accept=".pdf,.tex"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) onFile(file);
            e.target.value = "";
          }}
        />
      </label>
    </div>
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
