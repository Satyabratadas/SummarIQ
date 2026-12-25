import { MessageSquare, X } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { ApiError, sendFeedback } from "../lib/api";
import { Button } from "./ui/button";

const RATINGS = ["Not useful", "Slightly useful", "Useful", "Very useful", "Excellent"];
const FIELD = "mt-1.5 w-full rounded-xl border border-border bg-muted px-3 py-2.5 outline-none focus:border-primary focus:ring-2 focus:ring-primary/40";

type State = "open" | "sending" | "sent";

interface Props {
  /** A link instead of the form, on hosts that have no database for reviews. */
  url: string;
  /** What is open now: an arXiv ID, two of them, or "upload". */
  paper: string | null;
  className?: string;
}

export function Feedback({ url, paper, className }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [state, setState] = useState<State>("open");

  function show() {
    // A new form after one that was sent. A form that was only closed keeps its text.
    if (state === "sent") setState("open");
    dialog.current?.showModal();
  }

  if (url) {
    return (
      <Button variant="ghost" className={className} asChild>
        <a href={url} target="_blank" rel="noreferrer"><MessageSquare /> Feedback</a>
      </Button>
    );
  }
  return (
    <>
      <Button variant="ghost" className={className} onClick={show}>
        <MessageSquare /> Feedback
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby="feedback-title"
        onClick={(e) => e.target === e.currentTarget && dialog.current?.close()}
        className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-2xl bg-card p-0 text-base text-foreground backdrop:bg-black/50"
      >
        <FeedbackForm
          key={paper} // What was written about one paper is not sent for the next.
          paper={paper}
          state={state}
          onState={setState}
          onClose={() => dialog.current?.close()}
        />
      </dialog>
    </>
  );
}

interface FormProps {
  paper: string | null;
  state: State;
  onState: (state: State) => void;
  onClose: () => void;
}

function FeedbackForm({ paper, state, onState, onClose }: FormProps) {
  const [rating, setRating] = useState(0);
  const [name, setName] = useState("");
  const [comments, setComments] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!rating) return setProblem("Choose a rating from 1 to 5.");
    setProblem(null);
    onState("sending");
    try {
      await sendFeedback({ rating, name: name.trim(), comments: comments.trim(), paper });
      onState("sent");
      setRating(0);
      setComments("");
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "Your feedback was not sent. Please try again.");
      onState("open");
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
            onClick={() => onState("open")}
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
          {paper && (
            <p className="text-sm text-pretty text-muted-foreground">
              {paper === "upload"
                ? "We save that this is about an uploaded file, but not its name or text."
                : `We save that this is about ${paper.replace(",", " and ")}, so that we can look at it.`}
            </p>
          )}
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
