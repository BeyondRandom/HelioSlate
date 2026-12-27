import type { Dispatch, HTMLAttributes, SetStateAction } from "react";

/** All plots share the same touch, mouse and keyboard behavior. */
export function chartControls(
  count: number,
  select: (clientX: number, element: HTMLElement) => void,
  setIndex: Dispatch<SetStateAction<number | null>>,
): HTMLAttributes<HTMLDivElement> {
  return {
    tabIndex: count ? 0 : -1,
    onPointerDown: event => select(event.clientX, event.currentTarget),
    onPointerMove: event => select(event.clientX, event.currentTarget),
    onPointerCancel: () => setIndex(null),
    onPointerLeave: event => {
      if (event.pointerType !== "touch") setIndex(null);
    },
    onFocus: () => setIndex(current => current ?? count - 1),
    onBlur: () => setIndex(null),
    onKeyDown: event => {
      if (event.key === "Escape") return setIndex(null);
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const step = event.key === "ArrowLeft" ? -1 : 1;
      setIndex(current => Math.max(0, Math.min(count - 1, (current ?? count - 1) + step)));
    },
  };
}
