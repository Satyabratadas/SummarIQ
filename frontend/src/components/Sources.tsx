import { ArrowLeftRight, FileText, Plus, Upload, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { type DragEvent, useRef, useState } from "react";
import { fileProblem } from "../lib/api";
import type { Recent } from "../lib/recent";
import type { Page } from "./Header";
import GradualBlur from "./react-bits/GradualBlur";
import { RichText } from "./RichText";
import { Button } from "./ui/button";

export interface Outline {
  id: string;
  title: string;
}

interface Props {
  page: Page;
  /** Papers in one list, pairs in the other. */
  items: (Recent & { file?: boolean })[];
  current: string | null;
  outline: Outline[];
  active: string | undefined;
  onAdd: () => void;
  onOpen: (id: string) => void;
  onRemove: (id: string) => void;
  onUpload: (file: File) => void;
  onJump: (id: string) => void;
  maxUploadMb: number;
}

export function Sources(props: Props) {
  const { page, items, current, outline, active, onAdd, onOpen, onRemove, onUpload, onJump, maxUploadMb } = props;
  const [problem, setProblem] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const papers = page === "summarize";

  function upload(file: File | undefined) {
    if (!file) return;
    const found = fileProblem(file, maxUploadMb);
    setProblem(found);
    if (!found) onUpload(file);
  }

  const drop = papers && {
    onDragOver: (e: DragEvent) => {
      e.preventDefault();
      setDragging(true);
    },
    onDragLeave: (e: DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false);
    },
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      setDragging(false);
      upload(e.dataTransfer.files[0]);
    },
  };

  return (
    <div {...drop} className="relative flex h-full flex-col">
      <div className="flex gap-2 px-4 pb-3">
        <Button variant="outline" className="min-w-0 flex-1 px-2" onClick={onAdd}>
          <Plus /> {papers ? <span>Add<span className="sr-only"> a paper</span></span> : "New pair"}
        </Button>
        {papers && (
          <>
            <Button variant="outline" className="min-w-0 flex-1 px-2" onClick={() => picker.current?.click()}>
              <Upload /> Upload
            </Button>
            <input
              ref={picker}
              type="file"
              accept=".pdf,.tex"
              aria-label="Upload a paper"
              hidden
              onChange={(e) => {
                upload(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </>
        )}
      </div>
      <p role="alert" className="px-5 pb-3 text-sm font-medium text-warn empty:hidden">{problem}</p>

      <div className="relative min-h-0 flex-1">
        <div className="scroll h-full px-2 pb-4">
          {items.length === 0 ? (
            <p className="px-3 py-2 text-sm leading-relaxed text-pretty text-muted-foreground">
              {papers
                ? "Papers you open appear here. You can also drop a PDF or .tex file on this panel."
                : "Pairs you compare appear here."}
            </p>
          ) : (
            <ul className="space-y-0.5">
              <AnimatePresence initial={false}>
                {items.map((item) => (
                  <motion.li
                    key={item.id}
                    layout="position"
                    initial={{ opacity: 0, y: -8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, x: -16 }}
                    className="group relative"
                  >
                    <button
                      type="button"
                      onClick={() => onOpen(item.id)}
                      aria-current={item.id === current || undefined}
                      className="flex w-full gap-2.5 rounded-xl py-2.5 pr-10 pl-3 text-left text-sm leading-snug transition-colors hover:bg-muted aria-[current]:bg-accent aria-[current]:text-accent-foreground"
                    >
                      {papers
                        ? <FileText size={16} className="mt-0.5 shrink-0 text-primary" aria-hidden />
                        : <ArrowLeftRight size={16} className="mt-0.5 shrink-0 text-primary" aria-hidden />}
                      <span className="min-w-0">
                        <span className="line-clamp-2 font-medium break-words"><RichText text={item.title} /></span>
                        <span className="mt-0.5 block truncate text-xs text-muted-foreground">
                          {item.file ? "Upload, only in this tab" : item.id.replace(",", " and ")}
                        </span>
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() => onRemove(item.id)}
                      aria-label={`Remove ${item.title} from the list`}
                      className="absolute top-1.5 right-1 grid size-9 place-items-center rounded-lg text-muted-foreground transition-opacity hover:text-foreground focus-visible:opacity-100 group-hover:opacity-100 pointer-fine:opacity-0"
                    >
                      <X size={15} />
                    </button>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          )}

          {outline.length > 0 && (
            <nav aria-label="On this page" className="mt-6">
              <h3 className="px-3 pb-1.5 text-sm font-semibold">{papers ? "In this summary" : "In this comparison"}</h3>
              <ul className="ml-3 border-l border-border">
                {outline.map((part) => (
                  <li key={part.id} className="relative">
                    {active === part.id && (
                      <motion.span layoutId="part" className="absolute inset-y-1 -left-px w-0.5 rounded-full bg-primary" />
                    )}
                    <a
                      href={`#${part.id}`}
                      onClick={(e) => {
                        e.preventDefault();
                        onJump(part.id);
                      }}
                      aria-current={active === part.id ? "location" : undefined}
                      className="block truncate py-1.5 pr-3 pl-4 text-sm text-muted-foreground transition-colors hover:text-foreground aria-[current]:font-medium aria-[current]:text-foreground"
                    >
                      <RichText text={part.title} />
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </div>
        {/* Shows that the list goes on, and is gone at its end. */}
        <GradualBlur autoHide height="2.5rem" strength={0.35} layers={3} tint="var(--card)" zIndex={1} />
      </div>

      <div className="flex flex-wrap items-center border-t border-border px-2 py-1.5">
        <Button variant="ghost" className="px-3" asChild>
          <a href="https://github.com/Satyabratadas/SummarIQ" target="_blank" rel="noreferrer">Code on GitHub</a>
        </Button>
      </div>

      {dragging && (
        <div className="pointer-events-none absolute inset-2 grid place-items-center rounded-xl border-2 border-dashed border-primary bg-accent/95 font-medium text-accent-foreground">
          Drop the paper here
        </div>
      )}
    </div>
  );
}
