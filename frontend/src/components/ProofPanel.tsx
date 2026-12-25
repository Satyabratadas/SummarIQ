import { X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef } from "react";
import type { Claim, Passage } from "../lib/api";
import { closest, sentences } from "../lib/text";
import { RichText } from "./RichText";

interface Props {
  claim: Claim;
  id: string;
  passages: Record<string, Passage>;
}

export function Proof({ claim, id, passages }: Props) {
  const sources = claim.sources.flatMap((n) => passages[n] ?? []);
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={id}
        initial={{ opacity: 0, x: 16 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, transition: { duration: 0.1 } }}
      >
        {claim.warning && (
          <p className="mb-5 border-l-2 border-warn pl-3 text-sm text-warn">
            <strong>Check this yourself.</strong> {claim.warning}
          </p>
        )}
        <div className="space-y-7">
          {sources.map((source, i) => (
            <Source key={i} source={source} statement={claim.text} />
          ))}
        </div>
        {sources.length > 0 && (
          <p className="mt-6 border-t border-line pt-3 text-xs text-pretty text-soft">
            The marked sentence shares most words with the summary. Read around it to be sure.
          </p>
        )}
      </motion.div>
    </AnimatePresence>
  );
}

function Source({ source, statement }: { source: Passage; statement: string }) {
  const parts = useMemo(() => sentences(source.text), [source.text]);
  const marked = useMemo(() => closest(statement, parts), [statement, parts]);
  return (
    <section>
      <h3 className="text-sm font-semibold">
        <RichText text={source.section} />
        {source.page && <span className="font-normal text-soft">, page {source.page}</span>}
      </h3>
      <blockquote className="mt-2 font-paper text-[1.0625rem] leading-relaxed break-words">
        {parts.map((part, i) =>
          i === marked
            ? <mark key={i} className="marker"><RichText text={part} /></mark>
            : <RichText key={i} text={part} />,
        )}
      </blockquote>
    </section>
  );
}

/** On small screens the passage slides up over the summary. */
export function ProofSheet({ open, onClose, ...props }: Partial<Props> & { open: boolean; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (open && !element?.open) element?.showModal();
    if (!open && element?.open) element.close();
  }, [open]);

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      aria-label="From the paper"
      className="m-0 mt-auto max-h-[75dvh] w-full max-w-none overflow-y-auto rounded-t-2xl bg-sheet p-0 text-ink backdrop:bg-black/40"
    >
      {open && props.claim && (
        <motion.div initial={{ y: 60 }} animate={{ y: 0 }} className="px-5 pt-3 pb-10">
          <div className="sticky top-0 z-10 -mx-5 flex items-center justify-between bg-sheet px-5 py-1">
            <h2 className="text-sm text-soft">From the paper</h2>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="-mr-2 grid size-11 place-items-center rounded-full text-soft"
            >
              <X size={20} />
            </button>
          </div>
          <Proof claim={props.claim} id={props.id!} passages={props.passages!} />
        </motion.div>
      )}
    </dialog>
  );
}
