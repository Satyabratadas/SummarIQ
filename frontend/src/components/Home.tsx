import { motion } from "motion/react";
import type { Settings } from "../lib/api";
import { Headline, Landing } from "./Landing";
import { PaperInput } from "./PaperInput";
import { RichText } from "./RichText";

interface Props {
  onSubmit: (source: string | File) => void;
  error: string | null;
  initial: string;
  settings: Settings;
}

export function Home(props: Props) {
  return (
    <Landing settings={props.settings}>
      <div className="mx-auto grid w-full max-w-6xl items-center gap-x-14 gap-y-14 px-5 pt-8 pb-14 @xl:px-10 @xl:pt-14 @5xl:grid-cols-[1.1fr_1fr]">
        <div className="min-w-0">
          <Headline>Read the summary. Check it against the paper.</Headline>
          <p className="mt-5 mb-8 max-w-lg text-lg text-pretty text-muted-foreground">
            SummarIQ explains a research paper in plain English. Click any sentence to see the
            passage it came from.
          </p>
          <PaperInput {...props} />
        </div>
        <Proof />
      </div>
    </Landing>
  );
}

/** One real sentence and its source, from the LoRA paper. */
function Proof() {
  return (
    <figure className="min-w-0">
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        className="relative z-10 mr-6 rounded-xl border border-border bg-card p-5 shadow-[0_18px_40px_-28px_rgb(16_24_48/0.6)] sm:mr-16"
      >
        <p className="text-sm text-muted-foreground">The summary says</p>
        <p className="mt-1.5 leading-relaxed text-pretty">
          LoRA adds no delay when the model is used, because its small matrices are merged into the
          frozen weights.
        </p>
      </motion.div>
      <motion.div
        initial={{ opacity: 0, y: 28 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3, duration: 0.45 }}
        className="-mt-4 ml-4 rounded-sm bg-card px-6 pt-10 pb-8 font-paper shadow-[0_24px_60px_-32px_rgb(16_24_48/0.7)] ring-1 ring-border sm:ml-12 sm:px-9"
      >
        <p className="font-semibold">Our Method</p>
        <Lines widths={[100, 94, 72]} />
        <p className="my-4 text-center"><RichText text="$W = W_0 + BA$" /></p>
        <Lines widths={[100, 58]} />
        <p className="my-3 text-lg leading-relaxed">
          <mark className="marker" style={{ animationDelay: "900ms" }}>
            “we do not introduce any additional latency during inference compared to a fine-tuned
            model”
          </mark>
        </p>
        <Lines widths={[97, 100, 41]} />
      </motion.div>
      <figcaption className="mt-4 ml-4 text-sm text-muted-foreground sm:ml-12">
        From{" "}
        <a className="underline underline-offset-2 hover:text-foreground" href="https://arxiv.org/abs/2106.09685">
          LoRA, Hu et al.
        </a>
      </figcaption>
    </figure>
  );
}

export function Lines({ widths }: { widths: number[] }) {
  return (
    <div aria-hidden className="my-3 space-y-2.5">
      {widths.map((width, i) => (
        <div key={i} className="h-1.5 rounded-full bg-border" style={{ width: `${width}%` }} />
      ))}
    </div>
  );
}
