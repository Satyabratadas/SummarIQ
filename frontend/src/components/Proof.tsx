import { AnimatePresence, motion } from "motion/react";
import { useMemo } from "react";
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
          <p className="mt-6 border-t border-border pt-3 text-xs text-pretty text-muted-foreground">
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
        {source.page && <span className="font-normal text-muted-foreground">, page {source.page}</span>}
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
