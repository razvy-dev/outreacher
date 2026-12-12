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
      const gap = 8;
      const maxPanelHeight = 450;
      const minBelowSpace = 160;

      element.style.maxHeight = "none";
      const naturalHeight = Math.min(element.scrollHeight, maxPanelHeight);
      const spaceBelow = window.innerHeight - rect.bottom - gap - margin;
      const spaceAbove = rect.top - gap - margin;
      // Always open below the trigger and let the list scroll inside the
      // available space. Only flip up when there is almost no room below.
      const openAbove = spaceBelow < minBelowSpace && spaceAbove > spaceBelow;
      const available = Math.max(120, openAbove ? spaceAbove : spaceBelow);
      const height = Math.min(naturalHeight, available);

      element.style.maxHeight = `${Math.min(available, maxPanelHeight)}px`;
      element.style.maxWidth = `${window.innerWidth - margin * 2}px`;
      element.style.left = `${Math.max(margin, Math.min(rect.left, window.innerWidth - element.offsetWidth - margin))}px`;
      element.style.top = `${openAbove ? rect.top - gap - height : rect.bottom + gap}px`;
    };
    position();
    element
      .querySelector<HTMLElement>(
        "button:not(:disabled), input:not(:disabled), select:not(:disabled)",
      )
      ?.focus();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    // Options load asynchronously, so re-measure whenever the content resizes.
    const content = element.firstElementChild;
    const observer = new ResizeObserver(position);
    if (content) observer.observe(content);
    return () => {
      observer.disconnect();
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
