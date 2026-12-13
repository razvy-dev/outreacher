"use client";

import { createContext, useContext } from "react";

export type StaleNoticeValue = {
  /** Shows the "changed in another tab" notice at the top of the panel. */
  notifyStale: () => void;
  /** Hides it again, after any successful change. */
  clearStale: () => void;
};

const NOOP: StaleNoticeValue = {
  notifyStale: () => undefined,
  clearStale: () => undefined,
};

/**
 * A 409 stale response refetches the overview, which gives the role form and
 * draft editors new keys. Their own error state is discarded with them, so the
 * notice lives in the panel, above the parts that remount.
 */
export const StaleNoticeContext = createContext<StaleNoticeValue>(NOOP);

export function useStaleNotice(): StaleNoticeValue {
  return useContext(StaleNoticeContext);
}
