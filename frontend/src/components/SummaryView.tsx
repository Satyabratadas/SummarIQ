import { ArrowUpRight, Check, Link2, TriangleAlert } from "lucide-react";
import { motion } from "motion/react";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { type Claim, type Claims, type Summary, toClaims } from "../lib/api";
import { Proof, ProofSheet } from "./ProofPanel";
import { Formula, RichText } from "./RichText";

const PARTS = [
  ["problem", "Problem"],
  ["contributions", "Contributions"],
  ["method", "Method"],
  ["results", "Results"],
  ["limitations", "Limitations"],
] as const;

interface Chosen {
  id: string;
  claim: Claim;
}

const WIDE = "(min-width: 1024px)";

export function SummaryView({ data, onNew }: { data: Summary; onNew: () => void }) {
  const passages = data.passages ?? {};
  const traced = Object.keys(passages).length > 0;
  const first = toClaims(data.tldr)[0];
  const [chosen, setChosen] = useState<Chosen | null>(
    traced && first ? { id: "tldr-0", claim: first } : null,
  );
  const [sheet, setSheet] = useState(false);
  const [wide, setWide] = useState(() => matchMedia(WIDE).matches);
  useEffect(() => {
    const query = matchMedia(WIDE);
    const update = () => setWide(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  function choose(next: Chosen) {
    setChosen(next);
    if (!wide) setSheet(true);
  }

  const list = (value: Claims, name: string, large = false) => (
    <ClaimList
      claims={toClaims(value)} name={name} large={large} traced={traced}
      chosen={wide || sheet ? chosen?.id : undefined} onChoose={choose}
    />
  );

  const equations = data.important_equations ?? [];
  const links = useMemo(
    () => [
      ...PARTS.filter(([key]) => toClaims(data[key]).length || (key === "limitations" && traced)),
      ...(equations.length ? [["equations", "Key equations"] as const] : []),
      ...(data.sections?.length ? [["sections", "Section by section"] as const] : []),
    ],
    [data],
  );

  return (
    <main className="mx-auto w-full max-w-6xl px-5 pt-4 pb-24 sm:px-8">
      <motion.header initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="max-w-3xl">
        <h1 className="font-paper text-[clamp(1.9rem,4.5vw,3rem)] leading-[1.1] font-semibold text-balance">
          <RichText text={data.title || "Untitled paper"} />
        </h1>
        {data.authors && data.authors.length > 0 && <Authors names={data.authors} />}
        <div className="mt-5 flex flex-wrap gap-2 text-sm">
          {data.source_url && (
            <>
              <a
                href={data.source_url}
                target="_blank"
                rel="noreferrer"
                className="flex h-11 items-center gap-1.5 rounded-xl border border-line bg-sheet px-4 font-medium hover:border-soft"
              >
                Open on arXiv <ArrowUpRight size={15} />
              </a>
              <CopyLink />
            </>
          )}
          <button
            type="button"
            onClick={onNew}
            className="h-11 rounded-xl border border-line bg-sheet px-4 font-medium hover:border-soft"
          >
            Read another paper
          </button>
        </div>
        {data.truncated && <Note>This paper is long, so the ends of some sections were not read.</Note>}
        {data.ocr_pages && data.ocr_pages.length > 0 && (
          <Note>
            Read from a scan, so it may contain errors: page {data.ocr_pages.join(", ")}.
          </Note>
        )}
      </motion.header>

      <div className="mt-10 grid gap-x-14 lg:grid-cols-[minmax(0,1fr)_26rem]">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.08 }}
          className="min-w-0"
        >
          {list(data.tldr, "tldr", true)}
          {traced && (
            <p className="mt-3 text-sm text-soft">
              {wide ? "Click" : "Tap"} any sentence to see where it comes from.
            </p>
          )}

          {links.length > 2 && (
            <nav aria-label="Parts of the summary" className="mt-8 flex flex-wrap gap-x-5 gap-y-1 border-y border-line py-2 text-sm">
              {links.map(([key, title]) => (
                <a key={key} href={`#${key}`} className="py-2 text-soft hover:text-accent">{title}</a>
              ))}
            </nav>
          )}

          {PARTS.map(([key, title]) => {
            const claims = toClaims(data[key]);
            if (claims.length) return <Part key={key} id={key} title={title}>{list(claims, key)}</Part>;
            if (key !== "limitations" || !traced) return null;
            return (
              <Part key={key} id={key} title={title}>
                <p className="text-soft">None were found in the text. The paper may still have some.</p>
              </Part>
            );
          })}

          {equations.length > 0 && (
            <Part id="equations" title="Key equations">
              <div className="space-y-10">
                {equations.map((equation, i) => (
                  <div key={i}>
                    <div className="rounded-xl border border-line bg-sheet px-4 py-3">
                      <Formula latex={equation.latex} />
                    </div>
                    <div className="mt-3">{list(equation.explanation, `equation-${i}`)}</div>
                    {equation.symbols && equation.symbols.length > 0 && (
                      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 px-3 text-sm">
                        {equation.symbols.map((row, j) => (
                          <div key={j} className="contents">
                            <dt><RichText text={row.symbol} /></dt>
                            <dd className="min-w-0 text-soft"><RichText text={row.meaning} /></dd>
                          </div>
                        ))}
                      </dl>
                    )}
                  </div>
                ))}
              </div>
            </Part>
          )}
          {!equations.length && data.source_type === "pdf" && (
            <Note>Equations are available for arXiv links and LaTeX files, not for PDFs.</Note>
          )}

          {data.sections && data.sections.length > 0 && (
            <Part id="sections" title="Section by section">
              <div className="space-y-7">
                {data.sections.map((section, i) => (
                  <div key={i}>
                    <h3 className="mb-1.5 px-3 font-semibold"><RichText text={section.section_name} /></h3>
                    {list(section.section_summary, `section-${i}`)}
                  </div>
                ))}
              </div>
            </Part>
          )}
        </motion.div>

        {traced && wide && chosen && (
          <aside
            aria-label="From the paper"
            aria-live="polite"
            className="sticky top-6 max-h-[calc(100dvh-3rem)] self-start overflow-y-auto rounded-sm bg-sheet px-7 py-6 shadow-[0_24px_60px_-36px_rgb(16_24_48/0.7)] ring-1 ring-line"
          >
            <h2 className="mb-4 text-sm text-soft">From the paper</h2>
            <Proof claim={chosen.claim} id={chosen.id} passages={passages} />
          </aside>
        )}
      </div>

      {traced && !wide && (
        <ProofSheet
          open={sheet} onClose={() => setSheet(false)}
          claim={chosen?.claim} id={chosen?.id} passages={passages}
        />
      )}
    </main>
  );
}

function Part({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="mt-12 scroll-mt-6">
      <h2 className="mb-3 font-paper text-2xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="mt-4 text-sm text-pretty text-soft">{children}</p>;
}

function Authors({ names }: { names: string[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? names : names.slice(0, 6);
  return (
    <p className="mt-3 text-soft">
      {shown.join(", ")}
      {names.length > shown.length && (
        <>
          {" "}
          <button type="button" onClick={() => setAll(true)} className="underline underline-offset-2 hover:text-ink">
            and {names.length - shown.length} more
          </button>
        </>
      )}
    </p>
  );
}

function CopyLink() {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // The browser did not allow it. The address bar still has the link.
    }
  }
  return (
    <button
      type="button"
      onClick={copy}
      className="flex h-11 items-center gap-1.5 rounded-xl border border-line bg-sheet px-4 font-medium hover:border-soft"
    >
      {copied ? <Check size={15} /> : <Link2 size={15} />}
      <span aria-live="polite">{copied ? "Copied" : "Copy link"}</span>
    </button>
  );
}

interface ListProps {
  claims: Claim[];
  name: string;
  large: boolean;
  traced: boolean;
  chosen: string | undefined;
  onChoose: (chosen: Chosen) => void;
}

function ClaimList({ claims, name, large, traced, chosen, onChoose }: ListProps) {
  const size = large ? "text-xl leading-relaxed" : "leading-relaxed";
  if (!traced) {
    return claims.map((claim, i) => (
      <p key={i} className={`mb-2 text-pretty ${size}`}><RichText text={claim.text} /></p>
    ));
  }
  return (
    <ul className="-mx-3 space-y-1">
      {claims.map((claim, i) => {
        const id = `${name}-${i}`;
        const active = chosen === id;
        return (
          <li key={id}>
            <button
              type="button"
              aria-pressed={active}
              onClick={() => onChoose({ id, claim })}
              className={`relative w-full rounded-lg px-3 py-2 text-left text-pretty transition-colors ${size} ${
                active ? "" : "hover:bg-line/50"
              }`}
            >
              {active && (
                <motion.span
                  layoutId="chosen"
                  aria-hidden
                  className="absolute inset-0 rounded-lg border-l-4 border-marker bg-sheet shadow-sm"
                />
              )}
              <span className="relative">
                <RichText text={claim.text} />
                {claim.warning && (
                  <span className="ml-2 inline-flex items-center gap-1 text-sm font-medium whitespace-nowrap text-warn">
                    <TriangleAlert size={14} aria-hidden /> Check this
                  </span>
                )}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
