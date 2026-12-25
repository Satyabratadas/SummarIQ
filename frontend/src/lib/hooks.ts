import { type RefObject, useEffect, useState, useSyncExternalStore } from "react";

export function useMedia(query: string) {
  const [matches, setMatches] = useState(() => matchMedia(query).matches);
  useEffect(() => {
    const media = matchMedia(query);
    const update = () => setMatches(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);
  return matches;
}

/** For code that needs real colors and cannot use the ones of the style sheet. */
export function useDark() {
  return useSyncExternalStore(watchTheme, () => document.documentElement.classList.contains("dark"));
}

function watchTheme(changed: () => void) {
  const observer = new MutationObserver(changed);
  observer.observe(document.documentElement, { attributeFilter: ["class"] });
  return () => observer.disconnect();
}

/** The part that is being read: the last one whose heading has passed the top. */
export function useActivePart(ids: string[], scroller: RefObject<HTMLElement | null>) {
  const [active, setActive] = useState<string | undefined>();
  const key = ids.join(" ");
  useEffect(() => {
    const root = scroller.current;
    const all = key.split(" ").filter(Boolean);
    if (!root || !all.length) return setActive(undefined);
    const update = () => {
      const line = root.getBoundingClientRect().top + 120;
      const atEnd = root.scrollTop > 0 && root.scrollTop + root.clientHeight >= root.scrollHeight - 2;
      const passed = all.filter((id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= line);
      setActive(atEnd ? all.at(-1) : passed.at(-1) ?? all[0]);
    };
    update();
    root.addEventListener("scroll", update, { passive: true });
    return () => root.removeEventListener("scroll", update);
  }, [key, scroller]);
  return active;
}
