import { motion } from "motion/react";
import { useEffect, useState } from "react";

const LINES = [100, 92, 97, 64, 100, 88, 95, 40];

export function Reading({ name, onCancel }: { name: string; onCancel: () => void }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <main className="mx-auto w-full max-w-md px-5 pt-10 pb-20 text-center">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        aria-hidden
        className="mx-auto w-60 rounded-sm bg-sheet px-7 py-9 shadow-[0_24px_60px_-32px_rgb(16_24_48/0.7)] ring-1 ring-line"
      >
        <div className="mx-auto mb-7 h-2.5 w-3/4 rounded-full bg-soft/50" />
        <div className="space-y-3.5">
          {LINES.map((width, i) => (
            <div key={i} className="relative h-1.5 rounded-full bg-line" style={{ width: `${width}%` }}>
              <div
                className="scan absolute -inset-y-1 inset-x-0 origin-left bg-marker mix-blend-multiply dark:mix-blend-screen"
                style={{ animationDelay: `${i * 0.3}s`, animationFillMode: "backwards" }}
              />
            </div>
          ))}
        </div>
      </motion.div>
      <h1 className="mt-10 font-paper text-2xl font-semibold break-words" role="status">
        Reading {name}
      </h1>
      <p className="mt-2 text-pretty text-soft">
        {seconds < 25
          ? "A new paper usually takes 10 to 20 seconds. One that was read before opens at once."
          : "Still working. Long or scanned papers take more time."}
      </p>
      <p className="mt-4 text-sm text-soft tabular-nums" aria-hidden>{seconds} s</p>
      <button
        type="button"
        onClick={onCancel}
        className="mt-4 h-11 rounded-xl border border-line bg-sheet px-5 text-sm font-medium hover:border-soft"
      >
        Cancel
      </button>
    </main>
  );
}
