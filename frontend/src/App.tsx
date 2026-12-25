import { FlaskConical, Library } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { CompareHome } from "./components/CompareHome";
import { CompareStudio, type CompareTab } from "./components/CompareStudio";
import { ComparisonView } from "./components/ComparisonView";
import { Feedback } from "./components/Feedback";
import { Header, type Page } from "./components/Header";
import { Home } from "./components/Home";
import { OverviewStudio, type OverviewTab } from "./components/OverviewStudio";
import { OverviewView } from "./components/OverviewView";
import { Reading } from "./components/Reading";
import { type Outline, Sources } from "./components/Sources";
import { EmptyStudio, Studio, type StudioTab } from "./components/Studio";
import { SummaryView } from "./components/SummaryView";
import { type Side, Workspace } from "./components/Workspace";
import { ApiError, arxivId, compare, type Settings, type Summary, summarize } from "./lib/api";
import { type Comparison, groups } from "./lib/compare";
import { useActivePart, useMedia } from "./lib/hooks";
import { isOverview, type Overview, outlineOf } from "./lib/overview";
import { addRecent, loadRecent, type Recent, saveRecent } from "./lib/recent";
import { allClaims, type Chosen, parts } from "./lib/summary";

type Task =
  | { page: "summarize"; source: string | File }
  | { page: "compare"; first: string | File; second: string | File };

type State =
  | { view: "start"; page: Page; error: string | null; task: Task | null }
  | { view: "reading"; page: Page; task: Task }
  | { view: "summary"; page: "summarize"; key: string; data: Summary }
  | { view: "comparison"; page: "compare"; key: string; data: Comparison }
  | { view: "overview"; page: "compare"; key: string; data: Overview };

const start = (page: Page): State => ({ view: "start", page, error: null, task: null });

const comparison = (key: string, data: Comparison | Overview): State => isOverview(data)
  ? { view: "overview", page: "compare", key, data }
  : { view: "comparison", page: "compare", key, data };

/** What the address asks for: /, /?paper=ID, /?compare or /?compare=ID,ID */
function fromAddress(summarizer: boolean): Task | Page {
  const query = new URLSearchParams(location.search);
  if (!summarizer && !query.has("compare")) return "compare";
  const paper = arxivId(query.get("paper") ?? "");
  if (paper) return { page: "summarize", source: paper };
  if (!query.has("compare")) return "summarize";
  const [first, second] = query.get("compare")!.split(",").map(arxivId);
  return first && second ? { page: "compare", first, second } : "compare";
}

function toAddress(task: Task) {
  if (task.page === "compare") {
    const { first, second } = task;
    // Another browser cannot open a file of this one, so it has no address.
    return typeof first === "string" && typeof second === "string" ? `/?compare=${first},${second}` : "/?compare";
  }
  const id = typeof task.source === "string" ? arxivId(task.source) : null;
  return id ? `/?paper=${id}` : "/";
}

const nameOf = (paper: string | File) => typeof paper === "string" ? arxivId(paper) ?? paper : paper.name;

/** Name of a result in the list: an arXiv ID, two of them, or the names of files. */
function keyOf(task: Task) {
  if (task.page === "compare") {
    const { first, second } = task;
    if (typeof first === "string" && typeof second === "string") return `${first},${second}`;
    return `file:${nameOf(first)},${nameOf(second)}`;
  }
  return typeof task.source === "string" ? arxivId(task.source) ?? task.source : `file:${task.source.name}`;
}

function readingText(task: Task) {
  if (task.page === "compare") {
    return {
      title: `Comparing ${nameOf(task.first)} and ${nameOf(task.second)}`,
      usual: "A new pair can take a minute, and a long PDF longer. One that was compared before opens at once.",
    };
  }
  const { source } = task;
  return {
    title: `Reading ${typeof source === "string" ? arxivId(source) ?? source : source.name}`,
    usual: "A new paper usually takes 10 to 20 seconds. One that was read before opens at once.",
  };
}

export function App({ settings }: { settings: Settings }) {
  const { summarizer } = settings;
  const [state, setState] = useState<State>(() => {
    const wanted = fromAddress(summarizer);
    return start(typeof wanted === "string" ? wanted : wanted.page);
  });
  const running = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLElement>(null);
  const wide = useMedia("(min-width: 1024px)");
  const [recent, setRecent] = useState(loadRecent);
  /** Summaries of uploaded files, which only this tab has. */
  const [files, setFiles] = useState<Record<string, Summary>>({});
  /** The same for comparisons with an uploaded file. */
  const [compared, setCompared] = useState<Record<string, Comparison | Overview>>({});
  const [sheet, setSheet] = useState<Side | null>(null);
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [equation, setEquation] = useState(0);
  const [tab, setTab] = useState<StudioTab>("source");
  const [step, setStep] = useState(0);
  const [compareTab, setCompareTab] = useState<CompareTab>("written");

  // For two papers side by side: which of them the source and the open equation belong to.
  const [chosenSide, setChosenSide] = useState(0);
  const [equationSide, setEquationSide] = useState(0);
  const [overviewTab, setOverviewTab] = useState<OverviewTab>("source");

  const show = useCallback((next: State) => {
    setState(next);
    setSheet(null);
    if (next.view === "summary") {
      const traced = Object.keys(next.data.passages ?? {}).length > 0;
      setChosen((traced && allClaims(next.data)[0]) || null);
      setEquation(0);
      setTab("source");
    }
    if (next.view === "overview") {
      const side = next.data.summaries.findIndex((data) => Object.keys(data.passages ?? {}).length > 0);
      setChosen((side >= 0 && allClaims(next.data.summaries[side]!)[0]) || null);
      setChosenSide(Math.max(side, 0));
      setEquation(0);
      setEquationSide(0);
      setOverviewTab("source");
    }
    if (next.view === "comparison") {
      setStep(groups(next.data)[0]?.steps[0]?.number ?? 0);
      setCompareTab("written");
    }
    scroller.current?.scrollTo(0, 0);
  }, []);

  useEffect(() => saveRecent(recent), [recent]);

  const stop = useCallback(() => {
    running.current?.abort();
    running.current = null;
  }, []);

  const run = useCallback(async (task: Task) => {
    stop();
    const { signal } = (running.current = new AbortController());
    show({ view: "reading", page: task.page, task });
    const key = keyOf(task);
    try {
      if (task.page === "compare") {
        const data = await compare(task.first, task.second, signal);
        if (signal.aborted) return;
        show(comparison(key, data));
        if (key.startsWith("file:")) {
          setCompared((all) => ({ ...all, [key]: data }));
        } else {
          setRecent((list) => addRecent(list, { id: key, title: data.papers.map((p) => p.title).join(" and ") }));
        }
      } else {
        const data = await summarize(task.source, signal);
        if (signal.aborted) return;
        show({ view: "summary", page: "summarize", key, data });
        if (typeof task.source === "string") {
          setRecent((list) => addRecent(list, { id: key, title: data.title || key }));
        } else {
          setFiles((all) => ({ ...all, [key]: data }));
        }
      }
    } catch (error) {
      if (signal.aborted) return;
      if (!(error instanceof ApiError)) console.error(error);
      const message = error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
      show({ view: "start", page: task.page, error: message, task });
    }
  }, [show, stop]);

  // The address names the papers, so that a link can be shared and "back" works.
  useEffect(() => {
    const open = () => {
      const wanted = fromAddress(summarizer);
      if (typeof wanted !== "string") return void run(wanted);
      stop();
      show(start(wanted));
    };
    if (typeof fromAddress(summarizer) !== "string") open();
    addEventListener("popstate", open);
    return () => {
      removeEventListener("popstate", open);
      stop();
    };
  }, [run, show, stop, summarizer]);

  useEffect(() => {
    let title = state.page === "compare" ? "Compare papers" : null;
    if (state.view === "summary") title = state.data.title;
    if (state.view === "comparison" || state.view === "overview") title = state.data.papers.map((paper) => paper.title).join(" and ");
    document.title = title ? `${title.replace(/\$/g, "")} · SummarIQ` : "SummarIQ";
  }, [state]);

  function submit(task: Task) {
    history.pushState(null, "", toAddress(task));
    run(task);
  }

  function open(page: Page) {
    stop();
    const address = page === "compare" ? "/?compare" : "/";
    if (location.pathname + location.search !== address) history.pushState(null, "", address);
    show(start(page));
  }

  function openItem(id: string) {
    if (files[id]) {
      stop();
      if (location.search) history.pushState(null, "", "/");
      return show({ view: "summary", page: "summarize", key: id, data: files[id] });
    }
    if (compared[id]) {
      stop();
      if (location.pathname + location.search !== "/?compare") history.pushState(null, "", "/?compare");
      return show(comparison(id, compared[id]));
    }
    const [first, second] = id.split(",");
    submit(second ? { page: "compare", first: first!, second } : { page: "summarize", source: first! });
  }

  /** On small screens the studio opens over the page. */
  const toStudio = () => !wide && setSheet("studio");

  function choose(next: Chosen) {
    setChosen(next);
    setTab("source");
    toStudio();
    // From the studio, a statement can be far away from what is visible.
    document.getElementById(`statement-${next.id}`)?.scrollIntoView({ block: "nearest", behavior: calm("smooth") });
  }

  function chooseOf(side: number, next: Chosen) {
    setChosen(next);
    setChosenSide(side);
    setOverviewTab("source");
    toStudio();
    document.getElementById(`statement-${side}-${next.id}`)?.scrollIntoView({ block: "nearest", behavior: calm("smooth") });
  }

  /** The whole summary of one of two papers. It is already here, so nothing is asked again. */
  function openSummary({ papers, summaries }: Overview, side: number) {
    const { url, file } = papers[side]!;
    const id = arxivId(url ?? "");
    if (id) return submit({ page: "summarize", source: id });
    const key = `file:${file}`;
    setFiles((all) => ({ ...all, [key]: summaries[side]! }));
    history.pushState(null, "", "/");
    show({ view: "summary", page: "summarize", key, data: summaries[side]! });
  }

  function jump(id: string) {
    setSheet(null);
    // After the sheet has closed, or its focus rules stop the movement.
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: calm("smooth") }), wide ? 0 : 60);
  }

  let center: ReactNode;
  let studio: ReactNode = <EmptyStudio compare={state.page === "compare"} />;
  let outline: Outline[] = [];
  if (state.view === "reading") {
    center = <Reading {...readingText(state.task)} onCancel={() => open(state.page)} />;
  } else if (state.view === "summary") {
    const { data } = state;
    outline = parts(data);
    center = (
      <SummaryView
        key={state.key}
        data={data}
        chosen={(wide || sheet) && tab === "source" ? chosen?.id : undefined}
        onChoose={choose}
        onEquation={(i) => {
          setEquation(i);
          setTab("equations");
          toStudio();
        }}
        onCheck={() => {
          const first = allClaims(data).find(({ claim }) => claim.warning);
          if (first) choose(first);
        }}
      />
    );
    studio = (
      <Studio
        data={data} chosen={chosen} equation={equation} tab={tab}
        onTab={setTab} onChoose={choose} onEquation={setEquation}
      />
    );
  } else if (state.view === "comparison") {
    outline = [{ id: "overview", title: "Overview" }, ...groups(state.data)];
    center = (
      <ComparisonView
        key={state.key}
        data={state.data}
        chosen={(wide || sheet) && compareTab === "written" ? step : undefined}
        onChoose={(number) => {
          setStep(number);
          setCompareTab("written");
          toStudio();
        }}
      />
    );
    studio = <CompareStudio key={state.key} data={state.data} step={step} tab={compareTab} onTab={setCompareTab} />;
  } else if (state.view === "overview") {
    const { data } = state;
    const openEquation = (side: number, index: number) => {
      setEquationSide(side);
      setEquation(index);
      setOverviewTab("written");
    };
    outline = outlineOf(data);
    center = (
      <OverviewView
        key={state.key}
        data={data}
        chosen={(wide || sheet) && overviewTab === "source" && chosen ? { side: chosenSide, id: chosen.id } : null}
        onChoose={chooseOf}
        onEquation={(side, index) => {
          openEquation(side, index);
          toStudio();
        }}
        onOpen={(side) => openSummary(data, side)}
      />
    );
    studio = (
      <OverviewStudio
        key={state.key} data={data} tab={overviewTab} onTab={setOverviewTab}
        chosen={chosen && { side: chosenSide, item: chosen }}
        equation={{ side: equationSide, index: equation }}
        onChoose={chooseOf} onEquation={openEquation}
      />
    );
  } else if (state.page === "compare") {
    const { task, error } = state;
    center = (
      <CompareHome
        key={`compare ${error}`}
        onSubmit={(first, second) => submit({ page: "compare", first, second })}
        summarizer={summarizer}
        error={error}
        initial={task?.page === "compare" ? [task.first, task.second] : ["", ""]}
        maxUploadMb={settings.max_upload_mb}
        usesGoogle={settings.uses_google}
      />
    );
  } else {
    const { task, error } = state;
    center = (
      <Home
        key={`summarize ${error}`}
        onSubmit={(source) => submit({ page: "summarize", source })}
        error={error}
        initial={task?.page === "summarize" && typeof task.source === "string" ? task.source : ""}
        maxUploadMb={settings.max_upload_mb}
        usesGoogle={settings.uses_google}
      />
    );
  }

  // Also for a paper that could not be read, because that is worth a review too.
  const task = "task" in state ? state.task : null;
  const key = "key" in state ? state.key : task && keyOf(task);
  const about = key?.startsWith("file:") ? "upload" : key;
  const active = useActivePart(outline.map((part) => part.id), scroller);
  const items: (Recent & { file?: boolean })[] = state.page === "compare"
    ? [
        ...Object.entries(compared).map(([id, data]) => ({
          id, title: data.papers.map((paper) => paper.title).join(" and "), file: true,
        })),
        ...recent.filter((r) => r.id.includes(",")),
      ]
    : [
        ...Object.entries(files).map(([id, data]) => ({ id, title: data.title || id.slice(5), file: true })),
        ...recent.filter((r) => !r.id.includes(",")),
      ];

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <Header page={state.page} onOpen={open} summarizer={summarizer} feedback={wide && <Feedback url={settings.feedback_url} paper={about} className="px-3" />} />
      <Workspace
        scroller={scroller}
        open={sheet}
        onOpen={setSheet}
        feedback={<Feedback url={settings.feedback_url} paper={about} className="h-11 flex-auto px-2" />}
        sources={{
          title: state.page === "compare" ? "Comparisons" : "Sources",
          icon: Library,
          content: (
            <Sources
              page={state.page}
              items={items}
              current={"key" in state ? state.key : null}
              outline={outline}
              active={active}
              onAdd={() => open(state.page)}
              onOpen={openItem}
              onRemove={(id) => {
                setRecent((list) => list.filter((r) => r.id !== id));
                setFiles(({ [id]: _, ...rest }) => rest);
                setCompared(({ [id]: _, ...rest }) => rest);
              }}
              onUpload={(file) => submit({ page: "summarize", source: file })}
              onJump={jump}
              maxUploadMb={settings.max_upload_mb}
            />
          ),
        }}
        studio={{ title: "Research Studio", icon: FlaskConical, content: studio }}
      >
        {center}
      </Workspace>
    </div>
  );
}

function calm(behavior: ScrollBehavior): ScrollBehavior {
  return matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : behavior;
}
