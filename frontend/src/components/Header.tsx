import { Moon, Sun } from "lucide-react";
import { useState } from "react";

export function Header({ onHome }: { onHome: () => void }) {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  function toggle() {
    document.documentElement.classList.toggle("dark", !dark);
    localStorage.setItem("theme", dark ? "light" : "dark");
    setDark(!dark);
  }

  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-4 sm:px-8">
      <a
        href="/"
        onClick={(e) => {
          if (e.metaKey || e.ctrlKey || e.shiftKey) return;
          e.preventDefault();
          onHome();
        }}
        className="font-paper text-xl font-semibold"
      >
        Summar<span className="bg-marker px-0.5 text-on-marker">IQ</span>
      </a>
      <button
        type="button"
        onClick={toggle}
        aria-label={dark ? "Use light colors" : "Use dark colors"}
        className="grid size-11 place-items-center rounded-full text-soft transition-colors hover:bg-line/60 hover:text-ink"
      >
        {dark ? <Sun size={18} /> : <Moon size={18} />}
      </button>
    </header>
  );
}
