import { useEffect, useState } from "react";
import type { WeatherConditionKey } from "../types";
import { useSceneMotion } from "./sceneMotion";
import { loadWeather, paint, sheetsReady, weatherAssets } from "./weatherScene";

type WeatherProps = {
  condition: WeatherConditionKey;
  isDay?: boolean;
  compact?: boolean;
};

export function WeatherIllustration({ condition, isDay = true, compact = false }: WeatherProps) {
  const key = condition + (isDay ? "-day" : "-night");
  const [loaded, setLoaded] = useState(() => sheetsReady(weatherAssets(condition, isDay)) ? key : "");
  useEffect(() => {
    let active = true;
    loadWeather(condition, isDay).then(
      () => {
        if (active) setLoaded(key);
      },
      () => {
        if (active) setLoaded("unavailable");
      },
    );
    return () => {
      active = false;
    };
  }, [condition, isDay, key]);

  const failed = loaded === "unavailable";
  const canvas = useSceneMotion(
    300,
    246,
    (context, seconds) => {
      if (loaded === key) {
        paint(context, condition, isDay, seconds, compact, compact ? (condition.length % 6) * 0.95 : 0);
      }
    },
    compact ? 230 : 660,
  );

  const label = condition === "rime-fog" ? "Freezing fog" : condition.replaceAll("-", " ");
  return (
    <>
      <canvas
        ref={canvas}
        role="img"
        aria-label={label + (isDay ? "" : " at night")}
        width="300"
        height="246"
        className="weather-illustration"
        style={failed ? { display: "none" } : undefined}
      />
      {failed && <span className="weather-art-fallback">{label}</span>}
    </>
  );
}
