import { cn } from "cn";
import { Group, Panel, Separator, type SeparatorProps } from "react-resizable-panels";

export { Group as ResizablePanelGroup, Panel as ResizablePanel };

/** From shadcn/ui, but the space between two panels is the handle. */
export function ResizableHandle({ className, ...props }: SeparatorProps) {
  return (
    <Separator
      className={cn(
        "group flex w-3 items-center justify-center outline-none", className,
      )}
      {...props}
    >
      <span
        aria-hidden
        className="h-10 w-1 rounded-full bg-border transition-all group-hover:h-20 group-hover:bg-primary group-focus-visible:h-20 group-focus-visible:bg-primary group-data-[separator=active]:h-28 group-data-[separator=active]:bg-primary"
      />
    </Separator>
  );
}
