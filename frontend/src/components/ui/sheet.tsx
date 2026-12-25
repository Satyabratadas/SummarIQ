import { cn } from "cn";
import { XIcon } from "lucide-react";
import { Dialog } from "radix-ui";
import { type ReactNode, useRef } from "react";

interface Props {
  title: string;
  side: "left" | "bottom";
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}

/** From shadcn/ui. The movement is in styles.css. */
export function Sheet({ title, side, open, onClose, children }: Props) {
  const before = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root open={open} onOpenChange={(next) => !next && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay data-slot="sheet-overlay" className="fixed inset-0 z-40 bg-black/50" />
        <Dialog.Content
          data-slot="sheet-content"
          data-side={side}
          aria-describedby={undefined}
          // Back to the sentence or button that opened it.
          onOpenAutoFocus={() => { before.current = document.activeElement as HTMLElement | null; }}
          onCloseAutoFocus={() => before.current?.focus({ preventScroll: true })}
          className={cn(
            "fixed z-50 flex flex-col bg-card text-foreground shadow-xl outline-none",
            side === "left" ? "inset-y-0 left-0 w-[min(22rem,88vw)]" : "inset-x-0 bottom-0 h-[78dvh] rounded-t-3xl",
          )}
        >
          <div className="flex h-14 shrink-0 items-center justify-between pr-2 pl-5">
            <Dialog.Title className="font-semibold">{title}</Dialog.Title>
            <Dialog.Close
              aria-label="Close"
              className="grid size-11 place-items-center rounded-full text-muted-foreground hover:bg-accent"
            >
              <XIcon size={20} />
            </Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
