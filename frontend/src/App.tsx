import { useCallback, useEffect, useRef, useState } from "react";
import { Header } from "./components/Header";
import { Home } from "./components/Home";
import { Reading } from "./components/Reading";
import { SummaryView } from "./components/SummaryView";
import { ApiError, arxivId, type Summary, summarize } from "./lib/api";

type State =
  | { view: "home"; error: string | null; input: string }
  | { view: "reading"; name: string }
  | { view: "summary"; data: Summary };

const HOME: State = { view: "home", error: null, input: "" };

function linked() {
  return arxivId(new URLSearchParams(location.search).get("paper") ?? "");
}

export function App() {
  const [state, setState] = useState<State>(HOME);
  const running = useRef<AbortController | null>(null);

  const stop = useCallback(() => {
    running.current?.abort();
    running.current = null;
  }, []);

  const run = useCallback(async (source: string | File) => {
    stop();
    const controller = new AbortController();
    running.current = controller;
    const input = typeof source === "string" ? source : "";
    setState({ view: "reading", name: typeof source === "string" ? arxivId(source) ?? source : source.name });
    scrollTo(0, 0);
    try {
      const data = await summarize(source, controller.signal);
      if (controller.signal.aborted) return;
      setState({ view: "summary", data });
      scrollTo(0, 0);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (!(error instanceof ApiError)) console.error(error);
      const message = error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
      setState({ view: "home", error: message, input });
    }
  }, [stop]);

  // The address names the paper, so that a link can be shared and "back" works.
  useEffect(() => {
    const open = () => {
      const paper = linked();
      if (paper) return void run(paper);
      stop();
      setState(HOME);
    };
    if (linked()) open();
    addEventListener("popstate", open);
    return () => {
      removeEventListener("popstate", open);
      stop();
    };
  }, [run, stop]);

  useEffect(() => {
    const title = state.view === "summary" ? state.data.title : null;
    document.title = title ? `${title.replace(/\$/g, "")} · SummarIQ` : "SummarIQ";
  }, [state]);

  function submit(source: string | File) {
    const id = typeof source === "string" ? arxivId(source) : null;
    history.pushState(null, "", id ? `/?paper=${id}` : "/");
    run(source);
  }

  function home() {
    stop();
    if (location.search) history.pushState(null, "", "/");
    setState(HOME);
    scrollTo(0, 0);
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <Header onHome={home} />
      {state.view === "home" && (
        <Home key={state.error} onSubmit={submit} error={state.error} initial={state.input} />
      )}
      {state.view === "reading" && <Reading name={state.name} onCancel={home} />}
      {state.view === "summary" && <SummaryView data={state.data} onNew={home} />}
    </div>
  );
}
