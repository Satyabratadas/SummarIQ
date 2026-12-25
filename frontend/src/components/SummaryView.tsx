import { ArrowUpRight, Sigma, TriangleAlert } from "lucide-react";
import { motion } from "motion/react";
import { type ReactNode, useState } from "react";
import { type Claim, type Claims, type Summary, toClaims } from "../lib/api";
import { allClaims, type Chosen, noEquations, parts, placeNote } from "../lib/summary";
import { CopyLink } from "./CopyLink";
import { Reveal } from "./Reveal";
import { Formula, RichText } from "./RichText";
import { Button } from "./ui/button";

interface Props {
  data: Summary;
  /** The statement whose source is shown, if any. */
  chosen: string | undefined;
  onChoose: (chosen: Chosen) => void;
  onEquation: (index: number) => void;
  onCheck: () => void;
}

export function SummaryView({ data, chosen, onChoose, onEquation, onCheck }: Props) {
  const traced = Object.keys(data.passages ?? {}).length > 0;
  const equations = data.important_equations ?? [];
  const claims = allClaims(data);
  const doubtful = claims.filter(({ claim }) => claim.warning).length;

  const list = (value: Claims, name: string, large = false) => (
    <ClaimList claims={toClaims(value)} name={name} large={large} traced={traced} chosen={chosen} onChoose={onChoose} />
  );

  return (
    <article className="mx-auto w-full max-w-3xl px-5 pt-7 pb-24 @xl:px-10 @xl:pt-10">
      <Reveal>
        <header id="overview">
          <h1 className="font-paper text-3xl leading-[1.12] font-semibold text-balance @xl:text-[2.6rem]">
            <RichText text={data.title || "Untitled paper"} />
          </h1>
          {data.authors && data.authors.length > 0 && <Authors names={data.authors} />}
          <dl className="mt-5 flex flex-wrap gap-x-8 gap-y-3 text-sm">
            {data.source_type && (
              <Fact name="Read from">
                {data.source_type === "tex" ? "LaTeX source" : data.ocr_pages?.length ? "Scanned PDF" : "PDF"}
              </Fact>
            )}
            {traced && <Fact name="Statements">{claims.length} with sources</Fact>}
            {equations.length > 0 && <Fact name="Key equations">{equations.length}</Fact>}
            {doubtful > 0 && (
              <Fact name="To check yourself">
                <button
                  type="button"
                  onClick={onCheck}
                  className="flex items-center gap-1.5 font-medium text-warn underline underline-offset-2"
                >
                  <TriangleAlert size={14} aria-hidden /> {doubtful} {doubtful === 1 ? "statement" : "statements"}
                </button>
              </Fact>
            )}
          </dl>
          {data.source_url && (
            <div className="mt-5 flex flex-wrap gap-2">
              <Button variant="outline" asChild>
                <a href={data.source_url} target="_blank" rel="noreferrer">Open on arXiv <ArrowUpRight /></a>
              </Button>
              <CopyLink />
            </div>
          )}
          {data.truncated && <Note>This paper is long, so the ends of some sections were not read.</Note>}
          {data.ocr_pages && data.ocr_pages.length > 0 && (
            <Note>Read from a scan, so it may contain errors: page {data.ocr_pages.join(", ")}.</Note>
          )}
        </header>
      </Reveal>

      <Reveal order={1}>
        <div className="mt-8">{list(data.tldr ?? data.abstract_summary, "tldr", true)}</div>
        {traced && <Note>Choose any sentence to see where it comes from.</Note>}
      </Reveal>

      {parts(data).map(({ id, title }, i) => {
        if (id === "overview" || id === "equations" || id === "sections") return null;
        const value = toClaims(data[id]);
        return (
          <Part key={id} id={id} title={title} order={i + 1}>
            {value.length > 0
              ? list(value, id)
              : <p className="text-muted-foreground">None were found in the text. The paper may still have some.</p>}
          </Part>
        );
      })}

      {equations.length > 0 && (
        <Part id="equations" title="Key equations" order={5} still>
          <div className="space-y-8">
            {equations.map((equation, i) => (
              <div key={i}>
                <div className="rounded-xl border border-border bg-muted px-4 py-3"><Formula latex={equation.latex} /></div>
                {equation.place && <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{placeNote(equation.place)}</p>}
                <div className="mt-2">{list(equation.explanation, `equation-${i}`)}</div>
                {equation.symbols && equation.symbols.length > 0 && (
                  <Button variant="ghost" className="-ml-2 px-3 text-primary" onClick={() => onEquation(i)}>
                    <Sigma /> Explain the symbols
                  </Button>
                )}
              </div>
            ))}
          </div>
        </Part>
      )}
      {!equations.length && (data.page_equations === "failed" || data.page_equations === "unsupported") && (
        <Note>{noEquations(data)}</Note>
      )}

      {data.sections && data.sections.length > 0 && (
        <Part id="sections" title="Section by section" order={5}>
          <div className="space-y-7">
            {data.sections.map((section, i) => (
              <div key={i}>
                <h3 className="mb-1.5 font-semibold"><RichText text={section.section_name} /></h3>
                {list(section.section_summary, `section-${i}`)}
              </div>
            ))}
          </div>
        </Part>
      )}
    </article>
  );
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{name}</dt>
      <dd className="mt-0.5 font-medium">{children}</dd>
    </div>
  );
}

interface PartProps {
  id: string;
  title: string;
  order: number;
  still?: boolean;
  children: ReactNode;
}

function Part({ id, title, order, still, children }: PartProps) {
  return (
    <section id={id} className="mt-11 scroll-mt-6">
      <Reveal order={order} still={still}>
        <h2 className="mb-3 font-paper text-2xl font-semibold">{title}</h2>
        {children}
      </Reveal>
    </section>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="mt-4 text-sm text-pretty text-muted-foreground">{children}</p>;
}

function Authors({ names }: { names: string[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? names : names.slice(0, 6);
  return (
    <p className="mt-3 text-muted-foreground">
      {shown.join(", ")}
      {names.length > shown.length && (
        <>
          {" "}
          <button type="button" onClick={() => setAll(true)} className="underline underline-offset-2 hover:text-foreground">
            and {names.length - shown.length} more
          </button>
        </>
      )}
    </p>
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
              id={`statement-${id}`}
              aria-pressed={active}
              onClick={() => onChoose({ id, claim })}
              className={`relative w-full scroll-my-24 rounded-xl px-3 py-2 text-left text-pretty transition-colors ${size} ${
                active ? "" : "hover:bg-muted"
              }`}
            >
              {active && (
                <motion.span layoutId="chosen" aria-hidden className="absolute inset-0 rounded-xl border-l-4 border-marker bg-accent" />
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
