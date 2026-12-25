import { type LucideIcon, PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen } from "lucide-react";
import { motion } from "motion/react";
import { type ReactNode, type RefObject, useRef, useState } from "react";
import { type PanelImperativeHandle, useDefaultLayout } from "react-resizable-panels";
import { useMedia } from "../lib/hooks";
import { Button } from "./ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "./ui/resizable";
import { Sheet } from "./ui/sheet";
import { Tooltip } from "./ui/tooltip";

export type Side = "sources" | "studio";

interface SidePanel {
  title: string;
  icon: LucideIcon;
  content: ReactNode;
}

interface Props {
  sources: SidePanel;
  studio: SidePanel;
  /** For the bar at the bottom of small screens. */
  feedback: ReactNode;
  children: ReactNode;
  scroller: RefObject<HTMLElement | null>;
  /** The side panel that is open over the page. Only on small screens. */
  open: Side | null;
  onOpen: (side: Side | null) => void;
}

const RAIL = 56;

/** Three panels next to each other, or one with the others behind buttons on small screens. */
export function Workspace({ sources, studio, feedback, children, scroller, open, onOpen }: Props) {
  const wide = useMedia("(min-width: 1024px)");
  const layout = useDefaultLayout({ id: "workspace", storage: localStorage });
  const [moving, setMoving] = useState(false);

  // One place in the tree for both sizes would be nicer, but a panel needs its group.
  const center = (
    <main ref={scroller} className="scroll @container h-full rounded-2xl bg-card max-lg:rounded-b-none">
      {children}
    </main>
  );

  if (!wide) {
    return (
      <>
        <div className="min-h-0 flex-1 px-2">{center}</div>
        <nav aria-label="Panels" className="flex shrink-0 gap-1 border-t border-border bg-card p-1.5">
          {([["sources", sources, "Sources"], ["studio", studio, "Studio"]] as const).map(([side, panel, name]) => (
            <Button key={side} variant="ghost" className="h-11 flex-auto px-2" onClick={() => onOpen(side)}>
              <panel.icon /> {name}
            </Button>
          ))}
          {feedback}
        </nav>
        <Sheet title={sources.title} side="left" open={open === "sources"} onClose={() => onOpen(null)}>
          <div className="min-h-0 flex-1">{sources.content}</div>
        </Sheet>
        <Sheet title={studio.title} side="bottom" open={open === "studio"} onClose={() => onOpen(null)}>
          <div className="min-h-0 flex-1">{studio.content}</div>
        </Sheet>
      </>
    );
  }

  function move(action: () => void) {
    setMoving(true);
    // After the class is on the page, or the change is not animated.
    requestAnimationFrame(() => requestAnimationFrame(action));
    setTimeout(() => setMoving(false), 400);
  }

  return (
    <ResizablePanelGroup
      id="workspace"
      orientation="horizontal"
      defaultLayout={layout.defaultLayout}
      onLayoutChanged={layout.onLayoutChanged}
      className={`min-h-0 flex-1 px-3 pb-3 ${moving ? "panels-moving" : ""}`}
    >
      <CollapsiblePanel side="sources" panel={sources} size="22%" min={220} max="36%" onMove={move} />
      <ResizableHandle aria-label="Width of the sources" />
      <ResizablePanel id="center" defaultSize="50%" minSize={400}>{center}</ResizablePanel>
      <ResizableHandle aria-label="Width of the studio" />
      <CollapsiblePanel side="studio" panel={studio} size="28%" min={270} max="42%" onMove={move} />
    </ResizablePanelGroup>
  );
}

interface CollapsibleProps {
  side: Side;
  panel: SidePanel;
  size: string;
  min: number;
  max: string;
  onMove: (action: () => void) => void;
}

function CollapsiblePanel({ side, panel, size, min, max, onMove }: CollapsibleProps) {
  const handle = useRef<PanelImperativeHandle>(null);
  const [closed, setClosed] = useState(false);
  const left = side === "sources";
  const Close = left ? PanelLeftClose : PanelRightClose;
  const Open = left ? PanelLeftOpen : PanelRightOpen;
  const Icon = panel.icon;
  const name = panel.title.toLowerCase();

  return (
    <ResizablePanel
      id={side}
      panelRef={handle}
      defaultSize={size}
      minSize={min}
      maxSize={max}
      collapsible
      collapsedSize={RAIL}
      onResize={() => setClosed(handle.current?.isCollapsed() ?? false)}
    >
      <section aria-label={panel.title} className="h-full overflow-hidden rounded-2xl bg-card">
        {closed ? (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="h-full">
            <Tooltip text={`Show the ${name}`} side={left ? "right" : "left"}>
              <button
                type="button"
                onClick={() => onMove(() => handle.current?.expand())}
                aria-label={`Show the ${name}`}
                className="group flex h-full w-full flex-col items-center gap-5 rounded-2xl py-5 text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
              >
                <Open size={18} />
                <Icon size={18} />
                <span className="text-sm font-medium [writing-mode:vertical-rl]">{panel.title}</span>
              </button>
            </Tooltip>
          </motion.div>
        ) : (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            // Keeps its width while the panel closes, so that the text does not wrap again.
            style={{ minWidth: min }}
            className="flex h-full flex-col"
          >
            <div className="flex h-14 shrink-0 items-center gap-2 pr-2 pl-5">
              <Icon size={17} className="text-primary" aria-hidden />
              <h2 className="flex-1 font-semibold">{panel.title}</h2>
              <Tooltip text={`Hide the ${name}`}>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={`Hide the ${name}`}
                  onClick={() => onMove(() => handle.current?.collapse())}
                >
                  <Close />
                </Button>
              </Tooltip>
            </div>
            <div className="min-h-0 flex-1">{panel.content}</div>
          </motion.div>
        )}
      </section>
    </ResizablePanel>
  );
}
