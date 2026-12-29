import { FormEvent, useState } from "react";
import { api } from "../api";
import type { WeatherLocationSearchResult, WeatherResponse } from "../types";
import { SunIcon } from "./Icons";
import { WeatherIllustration } from "./WeatherIllustration";

function rounded(value: number | null | undefined, suffix = ""): string {
  return value == null ? "—" : `${Math.round(value)}${suffix}`;
}

function updatedAgo(value: string | undefined): string {
  if (!value) return "an unknown time ago";
  const elapsedMinutes = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60_000));
  if (elapsedMinutes < 1) return "less than a minute ago";
  if (elapsedMinutes === 1) return "1 minute ago";
  if (elapsedMinutes < 60) return `${elapsedMinutes} minutes ago`;
  const hours = Math.floor(elapsedMinutes / 60);
  if (hours === 1) return "1 hour ago";
  if (hours < 24) return `${hours} hours ago`;
  const days = Math.floor(hours / 24);
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

function dayName(value: string): string {
  const date = new Date(`${value}T12:00:00`);
  return new Intl.DateTimeFormat(undefined, { weekday: "short" }).format(date);
}

function weatherHeading(location?: string) {
  const place = location?.trim();
  return !place || /^home( weather)?$/i.test(place) ? "Weather at home" : `Weather in ${place}`;
}

function sunlightLabel({ current, stale }: WeatherResponse) {
  if (!current?.is_day || stale) return "Sunlight";
  const { shortwave_radiation_w_m2: radiation, cloud_cover_percent: clouds } = current;
  if (radiation == null || clouds == null) return "Sunlight";
  if (radiation >= 600 && clouds <= 35) return "Strong solar conditions";
  if (radiation >= 300 && clouds <= 70) return "Moderate solar conditions";
  return "Limited solar conditions";
}

export function WeatherCard({
  weather,
  readOnly,
  error,
  onSave,
}: {
  weather: WeatherResponse | null;
  readOnly: boolean;
  error: string | null;
  onSave: (latitude: number, longitude: number, label: string) => Promise<void>;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<WeatherLocationSearchResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [setupError, setSetupError] = useState<string | null>(null);

  const useDeviceLocation = () => {
    if (!navigator.geolocation) {
      setSetupError("This browser does not provide location access. Search for your city instead.");
      return;
    }
    setBusy(true);
    setSetupError(null);
    navigator.geolocation.getCurrentPosition(
      (position) => onSave(position.coords.latitude, position.coords.longitude, "Home weather")
        .catch((reason: unknown) => setSetupError(reason instanceof Error ? reason.message : "Weather setup failed."))
        .finally(() => setBusy(false)),
      () => {
        setBusy(false);
        setSetupError("Location was not shared. You can search for your city or postal code instead.");
      },
      { enableHighAccuracy: false, timeout: 12_000, maximumAge: 300_000 },
    );
  };

  const search = async (event: FormEvent) => {
    event.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    setSetupError(null);
    try {
      const next = await api.searchWeatherLocations(query.trim());
      setResults(next);
      if (!next.length) setSetupError("No matching places were found. Try a nearby city or postal code.");
    } catch (reason) {
      setSetupError(reason instanceof Error ? reason.message : "Location search failed.");
    } finally {
      setBusy(false);
    }
  };

  if (weather?.configured && (weather.unavailable || !weather.current)) {
    return (
      <section className="weather-card weather-unavailable glass-card">
        <div className="weather-setup-art"><WeatherIllustration condition="unavailable" /></div>
        <div className="weather-setup-copy weather-unavailable-copy">
          <p className="eyebrow">{weatherHeading(weather.location_label)}</p>
          <h2>Weather is taking a cloud break</h2>
          <p>{weather.message || "Current conditions could not be reached."} HelioSlate will try again automatically.</p>
          <p className="weather-unavailable-detail">Solar monitoring and history collection are still running normally.</p>
          <a className="weather-unavailable-attribution" href={weather.attribution_url} target="_blank" rel="noreferrer">Weather data by Open-Meteo</a>
        </div>
      </section>
    );
  }

  if (!weather?.configured || !weather.current) {
    return (
      <section className="weather-card weather-setup glass-card">
        <div className="weather-setup-art"><WeatherIllustration condition="partly-cloudy" /></div>
        <div className="weather-setup-copy">
          <p className="eyebrow">Weather context</p>
          <h2>Connect local weather to solar</h2>
          <p>{readOnly ? "The household host has not chosen a weather location yet." : "HelioSlate can pair current sky conditions and sunlight with your solar output. Your location stays on this host."}</p>
          {!readOnly && <>
            <button className="primary-button" type="button" onClick={useDeviceLocation} disabled={busy}>Use this device’s location</button>
            <form className="weather-location-search" onSubmit={search}>
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="City or postal code" aria-label="City or postal code" />
              <button className="secondary-button" disabled={busy}>Search</button>
            </form>
            {!!results.length && <div className="weather-search-results">{results.map((result) => <button type="button" key={`${result.latitude},${result.longitude}`} onClick={() => {
              setBusy(true);
              setSetupError(null);
              onSave(result.latitude, result.longitude, result.label)
                .catch((reason: unknown) => setSetupError(reason instanceof Error ? reason.message : "Weather setup failed."))
                .finally(() => setBusy(false));
            }}>{result.label}</button>)}</div>}
          </>}
          {(setupError || error) && <p className="weather-error">{setupError || error}</p>}
          <small>Location permission is optional. Coordinates are rounded before local storage.</small>
        </div>
      </section>
    );
  }

  const current = weather.current;
  return (
    <section className={`weather-card glass-card${current.is_day ? "" : " weather-night"}`}>
      <div className="weather-now-art"><WeatherIllustration condition={current.condition_key} isDay={current.is_day} /></div>
      <div className="weather-now">
        <div><p className="eyebrow">{weatherHeading(weather.location_label)}</p>
          <h2>{current.condition_key === "rime-fog" ? "Freezing fog" : current.condition_label}</h2>
        </div>
        <strong className="weather-temperature">{rounded(current.temperature_f, "°")}</strong>
        {current.condition_key === "rime-fog" && (
          <p className="weather-frost-note">Freezing fog can coat branches in a layer of ice called rime.</p>
        )}
        <dl className="weather-facts">
          <div><dt>Feels like</dt><dd>{rounded(current.apparent_temperature_f, "°")}</dd></div>
          <div><dt>Cloud cover</dt><dd>{rounded(current.cloud_cover_percent, "%")}</dd></div>
          <div><dt>Humidity</dt><dd>{rounded(current.humidity_percent, "%")}</dd></div>
          <div><dt>Wind</dt><dd>{rounded(current.wind_mph, " mph")}</dd></div>
          <div className="weather-sunlight">
            <dt><SunIcon width={16} height={16} />{sunlightLabel(weather)}</dt>
            <dd>{rounded(current.shortwave_radiation_w_m2, " W/m²")}</dd>
          </div>
        </dl>
        {weather.stale && <p className="weather-stale">Cached weather · updated {updatedAgo(weather.fetched_at)}</p>}
      </div>
      <div className="weather-forecast" aria-label="Four day weather forecast">
        {(weather.daily ?? []).map((day) => <article key={day.date}>
          <strong>{dayName(day.date)}</strong>
          <WeatherIllustration condition={day.condition_key} compact />
          <span>{rounded(day.temp_max_f, "°")} <small>{rounded(day.temp_min_f, "°")}</small></span>
          <small>{rounded(day.precip_probability_percent, "%")} precip.</small>
        </article>)}
      </div>
      <a className="weather-attribution" href={weather.attribution_url} target="_blank" rel="noreferrer">Weather data by Open-Meteo</a>
    </section>
  );
}
