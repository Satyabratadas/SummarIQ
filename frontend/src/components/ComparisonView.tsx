import { ArrowUpRight, ChevronDown, TriangleAlert } from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import {
  CHANGES, type ComparedPaper, type Comparison, formula, notation, place, type Side, type Step,
  type SymbolRow, type SymbolSide, verdict,
} from "../lib/compare";
import { CopyLink } from "./CopyLink";
import { Formula, RichText } from "./RichText";

const GROUPS = [
  ["changed", "What changed"],
  ["added", "New in the second paper"],
  ["removed", "Only in the first paper"],
  ["not sure", "Not sure"],
  ["same", "The same in both"],
] as const;

const NAMES = ["First paper", "Second paper"] as const;

export function ComparisonView({ data, onNew }: { data: Comparison; onNew: () => void }) {
  const [short, long] = verdict(data.check);
  const colored = data.steps.some((step) => step.first?.marked || step.second?.marked);
  return (
    <main className="mx-auto w-full max-w-6xl px-5 pt-4 pb-20 sm:px-8">
      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="sr-only">Comparison of two papers</h1>
        <div className="grid gap-x-10 gap-y-6 md:grid-cols-2">
          {data.papers.map((paper, i) => <Paper key={i} paper={paper} name={NAMES[i]!} />)}
        </div>
        <div className="mt-6 flex flex-wrap gap-2 text-sm">
          <CopyLink />
          <button
            type="button"
            onClick={onNew}
            className="h-11 rounded-xl border border-line bg-sheet px-4 font-medium hover:border-soft"
          >
            Compare other papers
          </button>
        </div>
      </motion.div>

      <motion.section
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="mt-10 border-l-4 border-marker pl-5"
      >
        <h2 className="font-paper text-2xl font-semibold sm:text-3xl"><RichText text={short} /></h2>
        {long && <p className="mt-2 max-w-3xl leading-relaxed text-soft"><RichText text={long} /></p>}
      </motion.section>

      {data.notation.length > 0 && (
        <p className="mt-6 max-w-3xl text-sm leading-relaxed text-soft">
          Both papers are shown with the symbols of the first. From the second paper,{" "}
          <RichText text={`${data.notation.map(notation).join(", ")}.`} />
        </p>
      )}
      {colored && (
        <p className="mt-6 flex flex-wrap gap-x-5 text-sm text-soft">
          <Key color="#2da44e">New in the second paper</Key>
          <Key color="#e5534b">Gone from the first paper</Key>
        </p>
      )}

      {GROUPS.map(([status, title]) => {
        const steps = data.steps.filter((step) => step.status === status);
        if (!steps.length) return null;
        return (
          <section key={status} className="mt-12">
            <h2 className="mb-4 font-paper text-2xl font-semibold">{title}</h2>
            <div className="space-y-4">
              {steps.map((step, i) => <StepRow key={i} step={step} order={i} />)}
            </div>
          </section>
        );
      })}

      {data.symbols.length > 0 && (
        <section className="mt-14">
          <h2 className="font-paper text-2xl font-semibold">How the symbols were matched</h2>
          <p className="mt-1 mb-4 text-soft">Open a symbol to see where each paper explains it.</p>
          <div className="divide-y divide-line rounded-xl border border-line bg-sheet">
            {data.symbols.map((row, i) => <SymbolMatch key={i} row={row} />)}
          </div>
        </section>
      )}
    </main>
  );
}

function Paper({ paper, name }: { paper: ComparedPaper; name: string }) {
  return (
    <div className="min-w-0">
      <p className="text-sm text-soft">{name}</p>
      <h2 className="mt-1 font-paper text-xl leading-snug font-semibold text-balance sm:text-2xl">
        <a href={paper.url} target="_blank" rel="noreferrer" className="hover:text-accent">
          <RichText text={paper.title} /> <ArrowUpRight size={16} className="inline text-soft" aria-label="on arXiv" />
        </a>
      </h2>
      {paper.source_type === "pdf" && (
        <p className="mt-1 text-sm text-soft">Read from the PDF, because arXiv has no LaTeX source to use.</p>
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

function StepRow({ step, order }: { step: Step; order: number }) {
  const sides = [step.first, step.second] as const;
  return (
    <motion.article
      initial={{ opacity: 0, y: 14 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -40px" }}
      transition={{ delay: Math.min(order, 4) * 0.06 }}
      className="rounded-xl border border-line bg-sheet"
    >
      <div className="grid divide-line max-md:divide-y md:grid-cols-2 md:divide-x">
        {sides.map((side, i) => (
          <div key={i} className="min-w-0 px-5 py-4">
            <p className="mb-1 text-xs text-soft">{NAMES[i]}</p>
            {side
              ? <Formula latex={side.marked ?? side.latex} />
              : <p className="py-2 text-sm text-soft">No such step</p>}
          </div>
        ))}
      </div>

      {step.changes.length > 0 && (
        <ul className="space-y-1.5 border-t border-line px-5 py-4 text-[0.9375rem]">
          {step.changes.map((change, i) => (
            <li key={i} className="formula leading-loose">
              <strong className="font-semibold">{CHANGES[change.change]}:</strong>{" "}
              <RichText text={formula(change.latex)} />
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
        <p className="flex gap-2 border-t border-line px-5 py-4 text-[0.9375rem] text-warn">
          <TriangleAlert size={17} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            {step.unsure.length > 0
              ? <>Nothing proves that these mean the same in both papers: <RichText text={step.unsure.map(formula).join(", ")} />.</>
              : "This step could not be read well enough to compare it."}
          </span>
        </p>
      )}

      <Fold title="As written in the papers" className="border-t border-line px-5">
        <div className="grid gap-x-10 gap-y-5 pb-5 md:grid-cols-2">
          {sides.map((side, i) => side && <Written key={i} side={side} name={NAMES[i]!} />)}
        </div>
      </Fold>
    </motion.article>
  );
}

function Written({ side, name }: { side: Side; name: string }) {
  return (
    <div className="min-w-0">
      <p className="text-sm font-semibold">{name}</p>
      <p className="text-sm text-soft"><RichText text={place(side)} /></p>
      <div className="mt-2"><Formula latex={side.original} /></div>
      {side.skipped.map((skipped, i) => (
        <p key={i} className="mt-2 text-sm text-soft">
          Next to it stands <RichText text={formula(skipped)} />, which is not a full equation and was left out.
        </p>
      ))}
    </div>
  );
}

function SymbolMatch({ row }: { row: SymbolRow }) {
  const sides = [row.first, row.second] as const;
  const symbols = [...new Set(sides.flatMap((side) => (side ? [formula(side.symbol)] : [])))];
  const plain = row.status === "same";
  return (
    <Fold
      className="px-5"
      title={
        <span className="flex flex-1 items-center justify-between gap-4 pr-3">
          <span className="text-lg"><RichText text={symbols.join(" → ")} /></span>
          <span className={`text-sm font-normal ${plain ? "text-soft" : "font-medium text-warn"}`}>
            {row.status.charAt(0).toUpperCase() + row.status.slice(1)}
          </span>
        </span>
      }
    >
      <p className="max-w-3xl">{row.reason}</p>
      <div className="mt-4 grid gap-x-10 gap-y-5 pb-5 md:grid-cols-2">
        {sides.map((side, i) => side?.quote && <Quote key={i} side={side} name={NAMES[i]!} />)}
      </div>
    </Fold>
  );
}

function Quote({ side, name }: { side: SymbolSide; name: string }) {
  return (
    <div className="min-w-0">
      <p className="text-sm font-semibold">{name}</p>
      <p className="text-sm text-soft"><RichText text={place(side)} /></p>
      <blockquote className="formula mt-2 font-paper leading-relaxed break-words">
        <RichText text={side.quote!} />
      </blockquote>
    </div>
  );
}

function Fold({ title, className, children }: { title: ReactNode; className?: string; children: ReactNode }) {
  return (
    <details className={`group ${className ?? ""}`}>
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        {title}
        <ChevronDown size={16} aria-hidden className="shrink-0 text-soft transition-transform group-open:rotate-180" />
      </summary>
      {children}
    </details>
  );
}
