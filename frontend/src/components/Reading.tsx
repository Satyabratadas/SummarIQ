import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { useDark } from "../lib/hooks";
import ShinyText from "./react-bits/ShinyText";
import { BorderBeam } from "./ui/border-beam";

const LINES = [100, 92, 97, 64, 100, 88, 95, 40];

interface Props {
  title: string;
  usual: string;
  onCancel: () => void;
}

export function Reading({ title, usual, onCancel }: Props) {
  const [seconds, setSeconds] = useState(0);
  const dark = useDark();
  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="mx-auto w-full max-w-md px-5 pt-10 pb-20 text-center">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        aria-hidden
        className="relative mx-auto w-60 rounded-md bg-card px-7 py-9 shadow-[0_24px_60px_-32px_rgb(16_24_48/0.7)] ring-1 ring-border"
      >
        <BorderBeam size={90} duration={7} borderWidth={2} colorFrom="var(--primary)" colorTo="var(--cyan)" />
        <div className="mx-auto mb-7 h-2.5 w-3/4 rounded-full bg-muted-foreground/50" />
        <div className="space-y-3.5">
          {LINES.map((width, i) => (
            <div key={i} className="relative h-1.5 rounded-full bg-border" style={{ width: `${width}%` }}>
              <div
                className="scan absolute -inset-y-1 inset-x-0 origin-left bg-marker mix-blend-multiply dark:mix-blend-screen"
                style={{ animationDelay: `${i * 0.3}s`, animationFillMode: "backwards" }}
              />
            </div>
          ))}
        </div>
      </motion.div>
      <h1 className="mt-10 font-paper text-2xl font-semibold break-words" role="status">
        <ShinyText
          color={dark ? "#ebe9f7" : "#1a1830"}
          shineColor={dark ? "#8f78ff" : "#8a72ee"}
          speed={2.2}
          delay={0.8}
          className="max-w-full"
        >
          {title}
        </ShinyText>
      </h1>
      <p className="mt-2 text-pretty text-muted-foreground">
        {seconds < 40 ? usual : "Still working. Long or scanned papers take more time."}
      </p>
      <p className="mt-4 text-sm text-muted-foreground tabular-nums" aria-hidden>{seconds} s</p>
      <button
        type="button"
        onClick={onCancel}
        className="mt-4 h-11 rounded-xl border border-border bg-card px-5 text-sm font-medium hover:border-muted-foreground"
      >
        Cancel
      </button>
    </div>
  );
}
