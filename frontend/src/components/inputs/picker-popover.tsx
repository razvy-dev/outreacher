"use client";

import { useLayoutEffect, useRef, type ReactNode, type RefObject } from "react";

type PickerPopoverProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  id: string;
  anchor: RefObject<HTMLButtonElement | null>;
  label?: string;
  children: ReactNode;
};

export function PickerPopover({
  open,
  onOpenChange,
  id,
  anchor,
  label = "Choose a value",
  children,
}: PickerPopoverProps) {
  const panel = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const element = panel.current;
    if (!element) return;
    const syncOpen = () => onOpenChange(element.matches(":popover-open"));
    element.addEventListener("toggle", syncOpen);
    return () => element.removeEventListener("toggle", syncOpen);
  }, [onOpenChange]);

  useLayoutEffect(() => {
    const element = panel.current;
    if (!element) return;
    if (!open) {
      element.hidePopover();
      return;
    }
    element.showPopover();
    const position = () => {
      const trigger = anchor.current;
      if (!trigger) return;
      const rect = trigger.getBoundingClientRect();
      const margin = 12;
      element.style.maxHeight = `${window.innerHeight - margin * 2}px`;
      element.style.maxWidth = `${window.innerWidth - margin * 2}px`;
      element.style.left = `${Math.max(margin, Math.min(rect.left, window.innerWidth - element.offsetWidth - margin))}px`;
      const below = rect.bottom + 8;
      element.style.top = `${below + element.offsetHeight <= window.innerHeight - margin ? below : Math.max(margin, rect.top - element.offsetHeight - 8)}px`;
    };
    position();
    element
      .querySelector<HTMLElement>(
        "button:not(:disabled), input:not(:disabled), select:not(:disabled)",
      )
      ?.focus();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
    };
  }, [open, anchor]);

  return (
    <div
      ref={panel}
      id={id}
      popover="auto"
      role="dialog"
      aria-label={label}
      className="ui-picker-popover"
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onOpenChange(false);
          anchor.current?.focus();
        }
      }}
    >
      {children}
    </div>
  );
}
