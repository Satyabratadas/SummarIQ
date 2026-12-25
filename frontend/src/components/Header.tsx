import { Moon, Sun } from "lucide-react";
import { type MouseEvent, useState } from "react";

export type Page = "summarize" | "compare";

interface Props {
  page: Page;
  onOpen: (page: Page) => void;
  summarizer: boolean;
}

export function Header({ page, onOpen, summarizer }: Props) {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  function toggle() {
    document.documentElement.classList.toggle("dark", !dark);
    localStorage.setItem("theme", dark ? "light" : "dark");
    setDark(!dark);
  }

  const link = (to: Page) => ({
    href: to === "compare" ? "/?compare" : "/",
    onClick: (e: MouseEvent) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return; // a new tab
      e.preventDefault();
      onOpen(to);
    },
  });

  return (
    <header className="mx-auto flex w-full max-w-6xl items-center gap-4 px-5 py-4 sm:gap-10 sm:px-8">
      <a {...link(summarizer ? "summarize" : "compare")} className="font-paper text-xl font-semibold">
        Summar<span className="bg-marker px-0.5 text-on-marker">IQ</span>
      </a>
      <nav aria-label="Main" className="flex gap-1 text-[0.9375rem] sm:gap-3">
        {(summarizer ? (["summarize", "compare"] as const) : []).map((to) => (
          <a
            key={to}
            {...link(to)}
            aria-current={page === to ? "page" : undefined}
            className="flex h-11 items-center border-b-2 border-transparent px-1.5 text-soft transition-colors hover:text-ink aria-[current=page]:border-marker aria-[current=page]:text-ink"
          >
            {to === "summarize" ? "Summarize" : "Compare"}
          </a>
        ))}
      </nav>
      <button
        type="button"
        onClick={toggle}
        aria-label={dark ? "Use light colors" : "Use dark colors"}
        className="-mr-3 ml-auto grid size-11 place-items-center rounded-full text-soft transition-colors hover:bg-line/60 hover:text-ink"
      >
        {dark ? <Sun size={18} /> : <Moon size={18} />}
      </button>
    </header>
  );
}
