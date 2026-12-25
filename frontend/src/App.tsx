import { useCallback, useEffect, useRef, useState } from "react";
import { CompareHome } from "./components/CompareHome";
import { ComparisonView } from "./components/ComparisonView";
import { Footer } from "./components/Feedback";
import { Header, type Page } from "./components/Header";
import { Home } from "./components/Home";
import { Reading } from "./components/Reading";
import { SummaryView } from "./components/SummaryView";
import { ApiError, arxivId, compare, type Settings, type Summary, summarize } from "./lib/api";
import type { Comparison } from "./lib/compare";

type Task =
  | { page: "summarize"; source: string | File }
  | { page: "compare"; first: string; second: string };

type State =
  | { view: "start"; page: Page; error: string | null; task: Task | null }
  | { view: "reading"; page: Page; task: Task }
  | { view: "summary"; page: "summarize"; data: Summary }
  | { view: "comparison"; page: "compare"; data: Comparison };

const start = (page: Page): State => ({ view: "start", page, error: null, task: null });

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
  if (task.page === "compare") return `/?compare=${task.first},${task.second}`;
  const id = typeof task.source === "string" ? arxivId(task.source) : null;
  return id ? `/?paper=${id}` : "/";
}

function readingText(task: Task) {
  if (task.page === "compare") {
    return {
      title: `Comparing ${task.first} and ${task.second}`,
      usual: "A new pair takes about half a minute. One that was compared before opens at once.",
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

  const stop = useCallback(() => {
    running.current?.abort();
    running.current = null;
  }, []);

  const run = useCallback(async (task: Task) => {
    stop();
    const { signal } = (running.current = new AbortController());
    setState({ view: "reading", page: task.page, task });
    scrollTo(0, 0);
    try {
      const next: State = task.page === "compare"
        ? { view: "comparison", page: "compare", data: await compare(task.first, task.second, signal) }
        : { view: "summary", page: "summarize", data: await summarize(task.source, signal) };
      if (signal.aborted) return;
      setState(next);
      scrollTo(0, 0);
    } catch (error) {
      if (signal.aborted) return;
      if (!(error instanceof ApiError)) console.error(error);
      const message = error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
      setState({ view: "start", page: task.page, error: message, task });
    }
  }, [stop]);

  // The address names the papers, so that a link can be shared and "back" works.
  useEffect(() => {
    const open = () => {
      const wanted = fromAddress(summarizer);
      if (typeof wanted !== "string") return void run(wanted);
      stop();
      setState(start(wanted));
    };
    if (typeof fromAddress(summarizer) !== "string") open();
    addEventListener("popstate", open);
    return () => {
      removeEventListener("popstate", open);
      stop();
    };
  }, [run, stop, summarizer]);

  useEffect(() => {
    let title = state.page === "compare" ? "Compare equations" : null;
    if (state.view === "summary") title = state.data.title;
    if (state.view === "comparison") title = state.data.papers.map((paper) => paper.title).join(" and ");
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
    setState(start(page));
    scrollTo(0, 0);
  }

  function view() {
    if (state.view === "reading") {
      return <Reading {...readingText(state.task)} onCancel={() => open(state.page)} />;
    }
    if (state.view === "summary") return <SummaryView data={state.data} onNew={() => open("summarize")} />;
    if (state.view === "comparison") return <ComparisonView data={state.data} onNew={() => open("compare")} />;
    const { task, error } = state;
    if (state.page === "compare") {
      return (
        <CompareHome
          key={`compare ${error}`}
          onSubmit={(first, second) => submit({ page: "compare", first, second })}
          onSummarize={summarizer ? () => open("summarize") : null}
          error={error}
          initial={task?.page === "compare" ? [task.first, task.second] : ["", ""]}
        />
      );
    }
    return (
      <Home
        key={`summarize ${error}`}
        onSubmit={(source) => submit({ page: "summarize", source })}
        error={error}
        initial={task?.page === "summarize" && typeof task.source === "string" ? task.source : ""}
      />
    );
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <Header page={state.page} onOpen={open} summarizer={summarizer} />
      {view()}
      <Footer feedbackUrl={settings.feedback_url} />
    </div>
  );
}
