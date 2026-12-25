import { MessageSquare, X } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { ApiError, sendFeedback } from "../lib/api";
import { Button } from "./ui/button";

const RATINGS = ["Not useful", "Slightly useful", "Useful", "Very useful", "Excellent"];
const FIELD = "mt-1.5 w-full rounded-xl border border-border bg-muted px-3 py-2.5 outline-none focus:border-primary focus:ring-2 focus:ring-primary/40";

/** A link to the form, or to `url` on hosts that lose their files. */
export function Feedback({ url }: { url: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  if (url) {
    return (
      <Button variant="ghost" className="px-3" asChild>
        <a href={url} target="_blank" rel="noreferrer"><MessageSquare /> Report a mistake</a>
      </Button>
    );
  }
  return (
    <>
      <Button variant="ghost" className="px-3" onClick={() => dialog.current?.showModal()}>
        <MessageSquare /> Send feedback
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby="feedback-title"
        onClick={(e) => e.target === e.currentTarget && dialog.current?.close()}
        // Escape closes only the form, not the sheet it may stand in.
        onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()}
        className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-2xl bg-card p-0 text-base text-foreground backdrop:bg-black/50"
      >
        <FeedbackForm onClose={() => dialog.current?.close()} />
      </dialog>
    </>
  );
}

function FeedbackForm({ onClose }: { onClose: () => void }) {
  const [rating, setRating] = useState(0);
  const [name, setName] = useState("");
  const [comments, setComments] = useState("");
  const [state, setState] = useState<"open" | "sending" | "sent">("open");
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!rating) return setProblem("Choose a rating from 1 to 5.");
    setProblem(null);
    setState("sending");
    try {
      await sendFeedback({ rating, name: name.trim(), comments: comments.trim() });
      setState("sent");
      setRating(0);
      setComments("");
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "Your feedback was not sent. Please try again.");
      setState("open");
    }
  }

  return (
    <div className="p-6">
      <div className="flex items-start justify-between gap-4">
        <h2 id="feedback-title" className="font-paper text-2xl font-semibold">
          {state === "sent" ? "Thank you" : "How useful is SummarIQ?"}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="-mt-2 -mr-2 grid size-11 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-muted"
        >
          <X size={20} />
        </button>
      </div>
      {state === "sent" ? (
        <div role="status">
          <p className="mt-2 text-muted-foreground">Your feedback was saved.</p>
          <button
            type="button"
            onClick={() => setState("open")}
            className="mt-4 h-11 text-sm underline underline-offset-2"
          >
            Send more
          </button>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-4 space-y-5">
          <fieldset>
            <legend className="sr-only">Rating</legend>
            <div className="grid grid-cols-5 gap-2">
              {RATINGS.map((label, i) => (
                <label
                  key={label}
                  className="grid h-12 cursor-pointer place-items-center rounded-xl border border-border text-lg font-semibold transition-colors hover:border-muted-foreground has-checked:border-marker has-checked:bg-marker has-checked:text-on-marker has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary"
                >
                  <input
                    type="radio"
                    name="rating"
                    className="sr-only"
                    checked={rating === i + 1}
                    onChange={() => {
                      setRating(i + 1);
                      setProblem(null);
                    }}
                    aria-label={`${i + 1}, ${label}`}
                  />
                  {i + 1}
                </label>
              ))}
            </div>
            <p className="mt-2 flex justify-between text-sm text-muted-foreground" aria-hidden>
              {rating ? <span>{RATINGS[rating - 1]}</span> : <><span>Not useful</span><span>Excellent</span></>}
            </p>
          </fieldset>
          <label className="block text-sm font-medium">
            What went well, or what was wrong?
            <textarea
              rows={4} maxLength={5000} value={comments}
              onChange={(e) => setComments(e.target.value)}
              className={`${FIELD} text-base font-normal`}
            />
          </label>
          <label className="block text-sm font-medium">
            Your name <span className="font-normal text-muted-foreground">(optional)</span>
            <input
              maxLength={100} value={name} autoComplete="name"
              onChange={(e) => setName(e.target.value)}
              className={`${FIELD} text-base font-normal`}
            />
          </label>
          <p role="alert" className="text-sm font-medium text-warn empty:hidden">{problem}</p>
          <button
            type="submit"
            disabled={state === "sending"}
            className="h-11 w-full rounded-xl bg-primary font-semibold text-primary-foreground disabled:opacity-60"
          >
            {state === "sending" ? "Sending…" : "Send feedback"}
          </button>
        </form>
      )}
    </div>
  );
}
