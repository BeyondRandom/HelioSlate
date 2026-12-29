import { createContext, useContext, useLayoutEffect, useRef } from "react";

export const MotionPaused = createContext(false);

type Draw = (context: CanvasRenderingContext2D, seconds: number, delta: number) => void;

// Each visible scene gets one update per display refresh. Keep its clock across
// updated measurements, and stop advancing it when hidden, paused or offscreen.
export function useSceneMotion(width: number, height: number, draw: Draw, maxWidth: number, animated = true) {
  const paused = useContext(MotionPaused);
  const canvas = useRef<HTMLCanvasElement>(null);
  const current = useRef(draw);
  const clock = useRef(0.64);
  const redraw = useRef<() => void>(() => {});
  useLayoutEffect(() => {
    current.current = draw;
    redraw.current();
  }, [draw]);
  useLayoutEffect(() => {
    const element = canvas.current!;
    const ctx = element.getContext("2d");
    if (!ctx) return;
    let frame = 0;
    let last: number | undefined;
    let inView = false;
    let disposed = false;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const active = () => animated && inView && !paused && !reduced.matches && !document.hidden && !disposed;

    function render(delta: number) {
      if (!ctx || disposed) return;
      clock.current += delta;
      ctx.setTransform(element.width / width, 0, 0, element.height / height, 0, 0);
      ctx.clearRect(0, 0, width, height);
      current.current(ctx, clock.current, delta);
    }

    function tick(now: number) {
      frame = 0;
      if (!active()) return;
      const delta = last == null ? 0 : Math.min(0.034, Math.max(0, (now - last) / 1000));
      last = now;
      render(delta);
      frame = requestAnimationFrame(tick);
    }

    function sync() {
      if (frame) cancelAnimationFrame(frame);
      last = undefined;
      frame = active() ? requestAnimationFrame(tick) : 0;
    }

    function resize() {
      const w = element.getBoundingClientRect().width;
      if (w <= 0 || disposed) return;
      const pixels = Math.min(maxWidth, Math.ceil(w * Math.max(1.65, devicePixelRatio)));
      if (element.width !== pixels) {
        element.width = pixels;
        element.height = Math.round((pixels * height) / width);
      }
      render(0);
    }

    redraw.current = () => {
      if (!frame && inView && !document.hidden) render(0);
    };
    const viewport = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      sync();
      if (inView && !frame) render(0);
    });
    const size = new ResizeObserver(resize);
    viewport.observe(element);
    size.observe(element);
    resize();
    document.addEventListener("visibilitychange", sync);
    reduced.addEventListener("change", sync);
    return () => {
      disposed = true;
      redraw.current = () => {};
      sync();
      viewport.disconnect();
      size.disconnect();
      document.removeEventListener("visibilitychange", sync);
      reduced.removeEventListener("change", sync);
    };
  }, [width, height, maxWidth, paused, animated]);
  return canvas;
}
