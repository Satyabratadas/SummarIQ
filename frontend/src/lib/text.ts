export interface Part {
  kind: "text" | "inline" | "display" | "note";
  value: string;
}

const MATH = /\$\$([\s\S]+?)\$\$|(?<!\\)\$((?:\\.|[^$\\])+)\$|\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]/g;
const NOTE = /\[(citation|ref|formula)\]/g;

/** Split text of papers and summaries into words, math and marks such as [citation]. */
export function parse(text: string): Part[] {
  const parts: Part[] = [];
  let end = 0;
  const words = (value: string) => {
    let from = 0;
    for (const m of value.matchAll(NOTE)) {
      if (m.index > from) parts.push({ kind: "text", value: plain(value.slice(from, m.index)) });
      parts.push({ kind: "note", value: m[1]! });
      from = m.index + m[0].length;
    }
    if (from < value.length) parts.push({ kind: "text", value: plain(value.slice(from)) });
  };
  for (const m of text.matchAll(MATH)) {
    words(text.slice(end, m.index));
    const display = m[1] ?? m[4];
    parts.push(
      display !== undefined
        ? { kind: "display", value: display }
        : { kind: "inline", value: (m[2] ?? m[3])! },
    );
    end = m.index + m[0].length;
  }
  words(text.slice(end));
  return parts;
}

/** "57\%" is LaTeX for "57%". */
function plain(text: string) {
  return text.replace(/\\([%&#_$])/g, "$1");
}

/** Sentences of a passage. Joined together they give the passage again. */
export function sentences(text: string): string[] {
  const math: string[] = [];
  // A formula on its own line also ends a sentence when a capital letter follows it.
  const hidden = text.replace(MATH, (m) => {
    const mark = /^(\$\$|\\\[)/.test(m) ? "\u0001" : "\u0000";
    return `${mark}${math.push(m) - 1}${mark}`;
  });
  return hidden
    .split(/(?<=(?:[.!?]["”)]?|\u0001)\s)(?=[A-Z•“\u0000])|(?=• )/)
    .filter(Boolean)
    .map((s) => s.replace(/[\u0000\u0001](\d+)[\u0000\u0001]/g, (_, i) => math[Number(i)]!));
}

const COMMON = new Set(
  "that this with from they their which while when where have been more than into such authors paper using used show shows these those also only does over between during".split(" "),
);

function terms(text: string) {
  const found = new Set<string>();
  for (const word of text.toLowerCase().replace(/(\d),(?=\d{3})/g, "$1").match(/\d+(?:\.\d+)?|[a-z]{4,}/g) ?? []) {
    if (!COMMON.has(word)) found.add(word.slice(0, 6));
  }
  return found;
}

/**
 * The sentence of a passage that shares most words and numbers with a statement, or -1.
 * Only an aid for the eye: it says where to look, not that the statement is proven.
 */
export function closest(statement: string, options: string[]) {
  const wanted = terms(statement);
  let best = -1;
  let most = 0;
  options.forEach((option, i) => {
    let score = 0;
    for (const term of terms(option)) if (wanted.has(term)) score += /^\d/.test(term) ? 2 : 1;
    if (score > most) [best, most] = [i, score];
  });
  return most >= 3 ? best : -1;
}
