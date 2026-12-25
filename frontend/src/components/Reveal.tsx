import { motion } from "motion/react";
import type { ReactNode } from "react";

interface Props {
  children: ReactNode;
  /** Its place on the page. Later parts follow a moment after the ones above. */
  order?: number;
  /** Fade only, for equations: they must not move. */
  still?: boolean;
  className?: string;
}

/** Brings a part of a result in once, when it opens. */
export function Reveal({ children, order = 0, still = false, className }: Props) {
  return (
    <motion.div
      initial={{ opacity: 0, y: still ? 0 : 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: Math.min(order, 5) * 0.06 }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
