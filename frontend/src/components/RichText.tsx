import katex from "katex";
import { memo } from "react";
import { parse } from "../lib/text";

// Not trusted: KaTeX escapes what it gets and ignores links and raw HTML in formulas.
function html(latex: string, displayMode: boolean) {
  return { __html: katex.renderToString(latex, { displayMode, throwOnError: false, trust: false }) };
}

export const Formula = memo(function Formula({ latex }: { latex: string }) {
  return (
    <div
      className="formula"
      tabIndex={0}
      role="group"
      aria-label="Formula, scrolls sideways when wide"
      dangerouslySetInnerHTML={html(latex, true)}
    />
  );
});

const NOTES: Record<string, string> = { citation: "[cited work]", ref: "[figure or table]", formula: "[formula]" };

export const RichText = memo(function RichText({ text }: { text: string }) {
  return parse(text).map((part, i) => {
    if (part.kind === "text") return <span key={i}>{part.value}</span>;
    if (part.kind === "note") {
      return <span key={i} className="text-[0.8em] text-muted-foreground">{NOTES[part.value]}</span>;
    }
    const block = part.kind === "display";
    return (
      <span
        key={i}
        className={block ? "formula my-2 block" : undefined}
        dangerouslySetInnerHTML={html(part.value, block)}
      />
    );
  });
});
