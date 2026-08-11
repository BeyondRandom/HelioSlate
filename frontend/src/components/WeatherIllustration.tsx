import { useId } from "react";
import type { WeatherConditionKey } from "../types";

export function WeatherIllustration({ condition, isDay = true }: { condition: WeatherConditionKey; isDay?: boolean }) {
  const instanceId = useId().replaceAll(":", "");
  const skyId = `weather-sky-${instanceId}`;
  const glowId = `weather-glow-${instanceId}`;
  const unavailable = condition === "unavailable";
  const cloudy = !["clear"].includes(condition);
  const mostlyCloudy = ["partly-cloudy", "overcast", "fog", "rime-fog", "unavailable"].includes(condition);
  const rain = ["drizzle", "freezing-drizzle", "rain", "freezing-rain", "rain-showers", "thunderstorm", "thunderstorm-hail"].includes(condition);
  const snow = ["snow", "snow-grains", "snow-showers"].includes(condition);
  const ice = ["freezing-drizzle", "freezing-rain", "rime-fog", "thunderstorm-hail"].includes(condition);
  const storm = ["thunderstorm", "thunderstorm-hail"].includes(condition);
  const fog = ["fog", "rime-fog"].includes(condition);

  return (
    <svg className={`weather-illustration weather-${condition}`} viewBox="0 0 240 170" role="img" aria-label={condition.replaceAll("-", " ")}>
      <defs>
        <linearGradient id={skyId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={unavailable ? "#29333d" : isDay ? "#203b4a" : "#171d36"} />
          <stop offset="1" stopColor={unavailable ? "#172029" : storm ? "#332d48" : "#13252d"} />
        </linearGradient>
        <filter id={glowId}><feGaussianBlur stdDeviation="5" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
      </defs>
      <rect x="2" y="2" width="236" height="166" rx="28" fill={`url(#${skyId})`} />
      {isDay ? (
        <g className="weather-celestial" filter={`url(#${glowId})`}>
          <circle cx="68" cy="56" r="25" fill="#ffd15a" />
          <path d="M68 17v-9M68 104v-9M29 56h-9M116 56h-9M40 28l-7-7M103 91l-7-7M40 84l-7 7M103 21l-7 7" stroke="#ffd15a" strokeWidth="5" strokeLinecap="round" />
        </g>
      ) : (
        <g className="weather-celestial"><path d="M87 24a30 30 0 1 0 21 51 34 34 0 0 1-21-51Z" fill="#dce9ff" /><circle cx="37" cy="30" r="2" fill="#fff" /><circle cx="129" cy="25" r="3" fill="#fff" /></g>
      )}
      {cloudy && (
        <g className="weather-cloud">
          <path d={mostlyCloudy ? "M42 105c-1-20 14-34 34-34 9-23 48-26 61 0 26-6 47 10 47 34Z" : "M68 103c0-15 12-26 27-26 9-20 41-20 50 2 20-3 35 9 35 24Z"} fill={storm ? "#778094" : "#d9e5e8"} />
          <circle cx="102" cy="91" r="3" fill="#78919a" /><circle cx="133" cy="91" r="3" fill="#78919a" />
          {unavailable ? <>
            <path d="M106 105q12-9 24 0" fill="none" stroke="#78919a" strokeWidth="3" strokeLinecap="round" />
            <path className="weather-tear" d="M139 96c0 0-6 8-6 12a6 6 0 0 0 12 0c0-4-6-12-6-12Z" fill="#61c8eb" />
          </> : <path d="M106 99q12 8 24 0" fill="none" stroke="#78919a" strokeWidth="3" strokeLinecap="round" />}
        </g>
      )}
      {fog && <g className="weather-fog" stroke="#b9d5da" strokeWidth="7" strokeLinecap="round"><path d="M35 121h147" /><path d="M57 140h142" /><path d="M30 157h105" /></g>}
      {rain && <g className="weather-rain" stroke={ice ? "#a9e8ff" : "#61c8eb"} strokeWidth="6" strokeLinecap="round"><path d="M75 119l-7 14" /><path d="M108 119l-7 14" /><path d="M141 119l-7 14" /><path d="M174 119l-7 14" /></g>}
      {snow && <g className="weather-snow" fill="#eaf8ff"><circle cx="72" cy="126" r="5" /><circle cx="105" cy="143" r="5" /><circle cx="139" cy="126" r="5" /><circle cx="172" cy="145" r="5" /></g>}
      {ice && <g fill="#b7f0ff"><path d="M88 139l5 8-5 8-5-8Z" /><path d="M151 135l5 8-5 8-5-8Z" /></g>}
      {storm && <path className="weather-lightning" d="M126 108h-17l-10 24h15l-8 30 32-39h-17Z" fill="#ffd15a" filter={`url(#${glowId})`} />}
      {!cloudy && <g fill="#fff" opacity=".7"><circle cx="162" cy="42" r="3" /><circle cx="194" cy="67" r="2" /></g>}
    </svg>
  );
}
