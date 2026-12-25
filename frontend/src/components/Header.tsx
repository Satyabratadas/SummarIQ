import { Moon, Sun } from "lucide-react";
import { motion } from "motion/react";
import { type MouseEvent, type ReactNode, useState } from "react";
import { Button } from "./ui/button";

export type Page = "summarize" | "compare";

interface Props {
  page: Page;
  onOpen: (page: Page) => void;
  summarizer: boolean;
  /** On wide screens. On others it is in the bar at the bottom. */
  feedback: ReactNode;
}

export function Header({ page, onOpen, summarizer, feedback }: Props) {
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
    <header className="flex h-16 shrink-0 items-center gap-3 px-4 sm:gap-8 sm:px-6">
      <a {...link(summarizer ? "summarize" : "compare")} className="font-paper text-xl font-semibold">
        Summar<span className="bg-marker px-0.5 text-on-marker">IQ</span>
      </a>
      {summarizer && (
        <nav aria-label="Main" className="flex rounded-xl bg-border/60 p-1 text-sm font-medium">
          {(["summarize", "compare"] as const).map((to) => (
            <a
              key={to}
              {...link(to)}
              aria-current={page === to ? "page" : undefined}
              className="relative flex h-9 items-center rounded-lg px-3 text-muted-foreground transition-colors hover:text-foreground aria-[current=page]:text-foreground sm:px-4"
            >
              {page === to && (
                <motion.span layoutId="page" className="absolute inset-0 rounded-lg bg-card shadow-sm dark:bg-accent" />
              )}
              <span className="relative">{to === "summarize" ? "Summarize" : "Compare"}</span>
            </a>
          ))}
        </nav>
      )}
      <div className="ml-auto flex items-center gap-2">
        {feedback}
        <Button
          variant="ghost"
          size="icon"
          onClick={toggle}
          aria-label={dark ? "Use light colors" : "Use dark colors"}
          className="rounded-full"
        >
          <motion.span key={String(dark)} initial={{ rotate: -60, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }}>
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </motion.span>
        </Button>
      </div>
    </header>
  );
}
