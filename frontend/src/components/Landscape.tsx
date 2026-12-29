import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import type { WeatherResponse } from "../types";
import { energyWeather, sceneModel, type EnergyWeather, type LandscapeView } from "./energyWeather";
import { advanceWind, newDrift } from "./sceneWind";
import { fogLayer, paintLandscape, type Pulse } from "./landscapePaint";
import { useSceneMotion } from "./sceneMotion";
import { loadSheet, sheetsReady } from "./weatherScene";
import "./energy.css";

function SkyLayer({ sky, view }: { sky: EnergyWeather; view: LandscapeView }) {
  const grid = view === "grid";
  const drift = useRef(newDrift());
  const canvas = useSceneMotion(grid ? 704 : 720, grid ? 230 : 270, (ctx, time, dt) => {
    advanceWind(drift.current, sky.winds, dt, view);
    paintLandscape(ctx, sky, time, view, drift.current, false);
  }, 1440);
  return <canvas className="sky-weather" ref={canvas} />;
}

export function useLandscape(weather: WeatherResponse | null, view: LandscapeView) {
  const sky = useMemo(() => energyWeather(weather), [weather]);
  const { dark, cover, orb, fog, thunder, snow, icy } = sky;
  const grid = view === "grid";
  const layers = Array.from(sky.assets).join(" ");
  const [loaded, setLoaded] = useState(() => sheetsReady(sky.assets) ? layers : "");
  useEffect(() => {
    if (!layers || sheetsReady(sky.assets)) return;
    let active = true;
    Promise.allSettled(Array.from(sky.assets, loadSheet)).then(() => {
      if (active) setLoaded(layers);
    });
    return () => { active = false; };
  }, [sky, layers]);
  const visible = layers !== "" && (loaded === layers || sheetsReady(sky.assets));
  const style = {
    "--daylight": fog ? .3 : 1 - cover * .58,
    "--atmosphere": fog ? .24 : 1 - cover * .46,
    "--brightness": (dark && sky.glaze ? .67 : 1) - cover * (thunder ? .17 : snow || sky.wet ? .03 : .09),
    "--saturation": 1 - cover * (fog || icy ? .33 : .16),
  } as CSSProperties;
  const classes = [
    grid ? "grid-scene" : "energy-scene", dark && "after-dark", sky.winter && "frost",
    sky.glaze && "glaze", sky.wet && "wet", fog && "misty", thunder && "tempest",
  ].filter(Boolean).join(" ");
  const model = sceneModel(sky, view);
  const background = (
    <>
      <div className="valley-sky" />
      {dark && orb && !fog && <div className="constellation" />}
      {orb && <div className="valley-orb" />}
      <div className={grid ? "grid-foothills" : "valley-ridge"} />
      {visible && sky.cover > 0 && <SkyLayer sky={sky} view={view} />}
      <div className={grid ? "grid-substation" : "valley-model"}
        style={{ backgroundImage: 'url("' + new URL(`../assets/energy/${model}.webp`, import.meta.url).href + '")' }} />
    </>
  );
  return { sky, view, visible, background, props: { className: classes, style, "data-sky": sky.key } };
}

// Paint the mist over the pulses in the very same frame that advances
// them. The cable drawing code supplies the actual position and color.
type DrawPower = (ctx: CanvasRenderingContext2D, time: number, delta: number, pulse?: Pulse) => void;
export function useForeground({ sky, view, visible }: ReturnType<typeof useLandscape>, powerMoving: boolean, draw: DrawPower) {
  const grid = view === "grid";
  const width = grid ? 704 : 720, height = grid ? 230 : 270;
  const drift = useRef(newDrift());
  const fog = useRef<ReturnType<typeof fogLayer> | null>(null);
  return useSceneMotion(width, height, (ctx, t, dt) => {
    if (visible) {
      advanceWind(drift.current, sky.winds, dt, view);
      paintLandscape(ctx, sky, t, view, drift.current, true);
    }
    if (visible && sky.fog) fog.current ??= fogLayer(width, height);
    else fog.current = null;
    draw(ctx, t, dt, fog.current?.pulse);
    fog.current?.paint(ctx, sky, t, view, drift.current);
  }, grid ? 1760 : 2160, powerMoving || (visible && (sky.fog || sky.glaze || sky.fall !== "none")));
}
