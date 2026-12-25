import { Check, Link2 } from "lucide-react";
import { useState } from "react";
import { Button } from "./ui/button";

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
    <Button variant="outline" onClick={copy}>
      {copied ? <Check /> : <Link2 />}
      <span aria-live="polite">{copied ? "Copied" : "Copy link"}</span>
    </Button>
  );
}
