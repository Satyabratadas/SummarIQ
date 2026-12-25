import { ArrowRight, FileText, Paperclip, X } from "lucide-react";
import { type DragEvent, type FormEvent, useId, useRef, useState } from "react";
import { arxivId, fileProblem } from "../lib/api";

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
}

export function PaperInput({ onSubmit, error, initial }: Props) {
  const [link, setLink] = useState(initial);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState(error);
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const id = useId();

  function choose(next: File | undefined) {
    if (!next) return;
    const found = fileProblem(next);
    setProblem(found);
    if (!found) setFile(next);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (file) return onSubmit(file);
    if (!link.trim()) return setProblem("Paste an arXiv link, or choose a file.");
    if (!arxivId(link)) {
      return setProblem("That is not an arXiv link. It looks like arxiv.org/abs/1706.03762.");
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
        className={`rounded-2xl border bg-sheet p-2 shadow-[0_12px_32px_-20px_rgb(16_24_48/0.45)] transition-colors focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/40 ${
          dragging ? "border-accent" : "border-line"
        }`}
      >
        <label htmlFor={id} className="sr-only">arXiv link or ID</label>
        {file ? (
          <div className="flex h-12 items-center gap-2 px-3">
            <FileText size={18} className="shrink-0 text-accent" />
            <span className="min-w-0 flex-1 truncate">{file.name}</span>
            <button
              type="button"
              aria-label="Remove the file"
              onClick={() => setFile(null)}
              className="grid size-10 place-items-center rounded-full text-soft hover:bg-page hover:text-ink"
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
            placeholder={dragging ? "Drop the paper here" : "Paste an arXiv link"}
            maxLength={300}
            autoComplete="off"
            spellCheck={false}
            aria-invalid={Boolean(problem)}
            aria-describedby={problem ? `${id}-problem` : undefined}
            className="h-12 w-full bg-transparent px-3 text-lg outline-none placeholder:text-soft"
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
            className="flex h-11 items-center gap-2 rounded-xl px-3 text-sm text-soft transition-colors hover:bg-page hover:text-ink"
          >
            <Paperclip size={16} /> <span>Upload <span className="max-[430px]:hidden">PDF or .tex</span><span className="min-[431px]:hidden">a file</span></span>
          </button>
          <button
            type="submit"
            className="flex h-11 items-center gap-2 rounded-xl bg-accent px-5 font-semibold text-on-accent transition-transform active:scale-[0.98]"
          >
            Summarize <ArrowRight size={16} />
          </button>
        </div>
      </form>

      <p id={`${id}-problem`} role="alert" className="mt-3 text-sm font-medium text-warn empty:hidden">
        {problem}
      </p>

      <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-soft">Try</span>
        {EXAMPLES.map(([name, paper]) => (
          <button
            key={paper}
            type="button"
            onClick={() => onSubmit(paper)}
            className="min-h-10 rounded-full border border-line bg-sheet px-3.5 transition-colors hover:border-accent hover:text-accent"
          >
            {name}
          </button>
        ))}
      </div>

      <p className="mt-5 max-w-md text-sm text-pretty text-soft">
        The text goes to an external AI service. Do not upload unpublished or confidential work.
      </p>
    </div>
  );
}
