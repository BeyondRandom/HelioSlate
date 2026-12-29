import { energyWeather, sceneModel } from "./components/energyWeather";
import { loadSheet, weatherAssets, type Asset } from "./components/weatherScene";
import type { WeatherResponse } from "./types";

const scenery = new Map<string, Promise<HTMLImageElement>>();
function preload(id: string) {
  const pending = scenery.get(id);
  if (pending) return pending;
  const img = new Image();
  img.decoding = "async";
  img.src = new URL(`./assets/energy/${id}.webp`, import.meta.url).href;
  const job = img.decode().then(() => img).catch(error => {
    scenery.delete(id);
    throw error;
  });
  scenery.set(id, job);
  return job;
}

export function prepareScene(report: WeatherResponse | null) {
  const sky = energyWeather(report);
  const layers = ["pass", sceneModel(sky, "overview")];
  // The Grid render shares the cache without delaying Overview's first paint.
  void preload(sceneModel(sky, "grid")).catch(() => undefined);
  if (sky.orb) layers.push(...(sky.dark ? ["moon"] : ["sun", "rays"]));
  const current = report?.current;
  const sheets = new Set<Asset>(sky.assets);
  const key = !report?.configured ? "partly-cloudy" :
    report.unavailable || !current ? "unavailable" : current.condition_key;
  for (const id of weatherAssets(key, current?.is_day ?? true)) sheets.add(id);
  for (const day of report?.daily ?? []) {
    for (const id of weatherAssets(day.condition_key, true)) sheets.add(id);
  }
  // Warm only the current and forecast scenes. Unused atlases can take
  // substantial decoded memory on a phone.
  const models = Promise.allSettled(layers.map(preload));
  void Promise.allSettled(Array.from(sheets, loadSheet));
  return models;
}

export function prepareBackdrop() {
  return Promise.allSettled([preload("pass")]);
}
