import { ArrowRight, FileText, Paperclip, X } from "lucide-react";
import { type DragEvent, type FormEvent, useId, useRef, useState } from "react";
import { arxivId, fileProblem, otherSource, type Settings } from "../lib/api";

const EXAMPLES = [
  ["Attention Is All You Need", "1706.03762"],
  ["LoRA", "2106.09685"],
  ["Adam", "1412.6980"],
  ["Mamba", "2312.00752"],
] as const;

interface Props {
  onSubmit: (source: string | File) => void;
  error: string | null;
  initial: string;
  settings: Settings;
}

export function PaperInput({ onSubmit, error, initial, settings }: Props) {
  const maxUploadMb = settings.max_upload_mb;
  const [link, setLink] = useState(initial);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState(error);
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const id = useId();

  function choose(next: File | undefined) {
    if (!next) return;
    const found = fileProblem(next, maxUploadMb);
    setProblem(found);
    if (!found) setFile(next);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (file) return onSubmit(file);
    if (!link.trim()) return setProblem("Paste an arXiv link or ID, or choose a file.");
    if (!arxivId(link)) {
      const other = otherSource(link);
      if (other) {
        return setProblem(`SummarIQ can open links from arXiv, but not from ${other === "a DOI" ? "other websites" : other}. Download the PDF and upload it here.`);
      }
      return setProblem("That is not an arXiv link or ID. They look like arxiv.org/abs/1706.03762 or 1706.03762.");
    }
    onSubmit(link.trim());
  }

  function drop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files[0]);
  }

  return (
    <div>
      <form
        onSubmit={submit}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={`rounded-2xl border bg-card p-2 shadow-[0_16px_40px_-28px_var(--primary)] transition-colors focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/40 ${
          dragging ? "border-primary" : "border-border"
        }`}
      >
        <label htmlFor={id} className="sr-only">arXiv link or ID</label>
        {file ? (
          <div className="flex h-12 items-center gap-2 px-3">
            <FileText size={18} className="shrink-0 text-primary" />
            <span className="min-w-0 flex-1 truncate">{file.name}</span>
            <button
              type="button"
              aria-label="Remove the file"
              onClick={() => setFile(null)}
              className="grid size-10 place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <X size={18} />
            </button>
          </div>
        ) : (
          <input
            id={id}
            value={link}
            onChange={(e) => {
              setLink(e.target.value);
              setProblem(null);
            }}
            placeholder={dragging ? "Drop the paper here" : "Paste an arXiv link or ID"}
            maxLength={300}
            autoComplete="off"
            spellCheck={false}
            aria-invalid={Boolean(problem)}
            aria-describedby={problem ? `${id}-problem` : undefined}
            className="h-12 w-full bg-transparent px-3 text-lg outline-none placeholder:text-muted-foreground"
          />
        )}
        <div className="flex items-center justify-between gap-2">
          <input
            ref={picker}
            type="file"
            accept=".pdf,.tex"
            hidden
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => picker.current?.click()}
            className="flex h-11 items-center gap-2 rounded-xl px-3 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <Paperclip size={16} /> <span>Upload <span className="max-[430px]:hidden">PDF or .tex</span><span className="min-[431px]:hidden">a file</span></span>
          </button>
          <button
            type="submit"
            className="flex h-11 items-center gap-2 rounded-xl bg-primary px-5 font-semibold text-primary-foreground transition-transform active:scale-[0.98]"
          >
            Summarize <ArrowRight size={16} />
          </button>
        </div>
      </form>

      <p id={`${id}-problem`} role="alert" className="mt-3 text-sm font-medium text-warn empty:hidden">
        {problem}
      </p>

      <p className="mt-4 text-sm text-pretty text-muted-foreground">
        For papers from IEEE, Springer or other websites, download the PDF and upload it.
      </p>

      <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted-foreground">Try</span>
        {EXAMPLES.map(([name, paper]) => (
          <button
            key={paper}
            type="button"
            onClick={() => onSubmit(paper)}
            className="min-h-10 rounded-full border border-border bg-card px-3.5 transition-colors hover:border-primary hover:text-primary"
          >
            {name}
          </button>
        ))}
      </div>

      <p className="mt-5 max-w-lg text-sm leading-relaxed text-pretty text-muted-foreground">
        <strong className="font-medium text-foreground">Privacy:</strong>{" "}
        {settings.uses_google ? (
          <>
            the text of the paper, and images of the pages of a PDF, go to Google Gemini. Google may use them to
            improve its products, and people may read them for that (
            <a
              href="https://ai.google.dev/gemini-api/terms"
              target="_blank"
              rel="noreferrer"
              className="underline underline-offset-2 hover:text-foreground"
            >
              terms
            </a>
            ).
          </>
        ) : "the text of the paper, and images of the pages of a PDF, go to an external AI service."}{" "}
        SummarIQ keeps the result, not your file, for about 90 days. Do not upload unpublished or
        confidential work.
      </p>
    </div>
  );
}
