import { Check, Link2 } from "lucide-react";
import { useState } from "react";

export function CopyLink() {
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
