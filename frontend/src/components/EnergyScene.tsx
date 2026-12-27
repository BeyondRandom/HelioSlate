import { useId } from "react";

type SceneProps = { solar: number | null; grid: number | null; importing: boolean; night: boolean };

function Cable({ path, watts, reverse = false }: { path: string; watts: number | null; reverse?: boolean }) {
  const active = watts != null && watts > 0;
  return (
    <g fill="none" strokeLinecap="round" strokeLinejoin="round">
      <path d={path} stroke="#0b1422" strokeWidth="9" />
      <path d={path} stroke={active ? "currentColor" : "#445368"} strokeWidth="2" opacity=".65" />
      {active && (
        <path d={path} className="current-pulse" pathLength="100" strokeWidth="4"
          stroke="currentColor" strokeDasharray="6 19"
          style={{ animationDirection: reverse ? "reverse" : "normal",
            animationDuration: watts > 3000 ? "1.15s" : watts > 800 ? "1.65s" : "2.3s" }} />
      )}
    </g>
  );
}

// The three landmarks and their labels share the same horizontal thirds.
export function EnergyScene({ solar, grid, importing, night }: SceneProps) {
  const id = useId().replaceAll(":", "");
  const paint = (name: string) => `url(#${id}-${name})`;
  const lit = (solar ?? 0) > 0;
  return (
    <svg className={`energy-scene${lit ? " sunlit" : ""}`} viewBox="0 0 720 236" aria-hidden="true">
      <defs>
        <radialGradient id={id+"-sun"}>
          <stop stopColor="#ffbe54" stopOpacity=".55" />
          <stop offset=".4" stopColor="#f2a356" stopOpacity=".17" />
          <stop offset="1" stopColor="#e1824d" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id+"-land"} x2="0" y2="1">
          <stop stopColor="#355369" stopOpacity=".48" />
          <stop offset="1" stopColor="#1b2b3c" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={id+"-roof"} x2=".8" y2="1">
          <stop stopColor="#7097aa" /><stop offset="1" stopColor="#263f56" />
        </linearGradient>
        <linearGradient id={id+"-cell"} x2=".5" y2="1">
          <stop stopColor="#94bfce" /><stop offset=".35" stopColor="#3e688c" /><stop offset="1" stopColor="#1c3454" />
        </linearGradient>
        <linearGradient id={id+"-glass"} x2=".1" y2="1">
          <stop stopColor="#ffdc96" /><stop offset="1" stopColor="#cd824a" />
        </linearGradient>
        <pattern id={id+"-tiles"} width="14" height="12" patternUnits="userSpaceOnUse">
          <rect width="14" height="12" fill="none" stroke="#dbf1ff" strokeWidth=".9" />
          <path d="M7 0v12" stroke="#e4f1ff" strokeOpacity=".4" strokeWidth=".6" />
        </pattern>
        <path id={id+"-pine"} d="M0 0l-6 16h3l-7 15h5l-9 17h28L5 31h5L3 16h3Z" />
      </defs>
      {night && !lit && <g fill="#d9ecff">
        <path d="M136 28a27 27 0 1 0 20 41 29 29 0 0 1-20-41Z" />
        <g opacity=".65">
          <circle cx="58" cy="29" r="1.6" /><circle cx="100" cy="70" r="1.2" />
          <circle cx="195" cy="24" r="1.6" /><circle cx="290" cy="47" r="1.2" />
          <circle cx="413" cy="22" r="1.5" /><circle cx="536" cy="35" r="1.1" />
          <circle cx="561" cy="57" r="1.4" /><circle cx="662" cy="28" r="1.7" />
        </g>
      </g>}
      {lit && <g className="scene-sun">
        <circle cx="129" cy="64" r="159" fill={paint("sun")} />
        <circle cx="129" cy="64" r="29" fill="#ffdb86" />
        {[37,48,63].map(r=><circle key={r} cx="129" cy="64" r={r} fill="none" stroke="#ffda81" strokeOpacity=".16" />)}
      </g>}
      <path d="M0 112 74 77 107 96 172 71 242 105 320 68 409 93 500 50 552 85 623 70 720 99V195H0Z" fill={paint("land")} />
      <path d="M0 127 86 98 182 126 266 91 344 121 417 107 477 88 536 111 642 88 720 130V205H0Z" fill={paint("land")} />
      <g fill="none" stroke="#99bbce" strokeOpacity=".17" strokeLinecap="round">
        <path d="M3 124Q79 88 141 117T288 113M442 113l58-21 66 32 83-30 68 32" />
        <path className="scene-cloud" d="M183 47h57m-40-6h26m226 15h39m-6-5h21M34 64h42" strokeWidth="2" />
      </g>
      <g fill="#1c3546">
        {[[25,114,1],[50,126,.7],[225,100,1.4],[257,117,.9],[287,92,1.6],[450,84,1.7],[476,119,1],[515,129,.7],[655,105,1.3],[685,91,1.6]].map(([x,y,s])=>
          <use key={x} href={`#${id}-pine`} transform={`translate(${x} ${y}) scale(${s})`} />)}
      </g>
      <path d="M0 171Q113 150 199 160T397 161Q492 147 720 172V236H0Z" fill={paint("land")} />
      <g fill="#0d1926" stroke="#58758b" strokeWidth="1.2" strokeLinejoin="round">
        <path d="M40 171 94 155 200 165 145 185Z M558 164 596 153 651 167 611 180Z M263 166 378 142 463 162 350 190Z" />
      </g>
      <g className="solar-text"><Cable path="M120 178v16q0 12 12 12h182q12 0 12-12v-10" watts={solar} /></g>
      <g className={importing ? "import-text" : "export-text"}>
        <Cable path="M393 182v12q0 12 12 12h183q12 0 12-12v-18" watts={grid} reverse={importing} />
      </g>
      <g fill="none" stroke="#7a96a7" strokeWidth="4">
        <path d="M86 140v24m59-17v27m-30-30-25 21m89-21-29 28" />
      </g>
      <g transform="matrix(1 .11 -.52 1 77 92)">
        <rect width="112" height="48" y="4" rx="2" fill="#101e32" stroke="#627d93" />
        <rect width="112" height="48" rx="2" fill={paint("cell")} stroke={lit ? "#ffe3a6" : "#93aec8"} strokeWidth="2" />
        <rect width="112" height="48" fill={paint("tiles")} />
        <path d="M56 0v48M0 24h112" stroke="#bcd2da" strokeWidth="2" />
      </g>
      <g strokeLinejoin="round">
        <path d="M286 113 328 74 365 113v65l-79-15Z" fill="#5f8496" />
        <path d="M365 113 435 100v62l-70 16Z" fill="#34556c" />
        <path d="M323 65 397 54 446 101 365 118Z" fill={paint("roof")} stroke="#98c5d4" strokeWidth="2" />
        <path d="M278 112 323 65 370 117l-8 2-39-42-38 39Z" fill="#9ad9ea" />
        <path d="M341 78 393 70 415 92 362 101Z" fill="#18314e" stroke="#90b4c7" />
        <path d="M354 76l22 23m-9-25 22 23m-9-25 22 23m-51-6 53-9" stroke="#7398ae" fill="none" />
        <path d="M315 169v-44l23 3v45Z" fill="#182d42" />
        <g fill={paint("glass")} stroke="#1b3143" strokeWidth="3">
          <path d="M294 122l14 2v22l-14-2Zm50 6 13 2v22l-13-2Z M376 130l47-10v30l-47 10Z" />
          <path d="M391 127v29m17-33v29" />
          <circle cx="323" cy="104" r="7" />
        </g>
        <path d="M316 168l22 4-17 6-23-4Z" fill="#7494a4" />
      </g>
      <g fill="none" stroke="#87afbc" strokeWidth="3" strokeLinejoin="round">
        <path d="M572 171 588 91 600 34 612 91 628 171M580 132h40M587 94h26M592 70h16M572 171l48-39-33-38 21-24-8-36-8 36 21 24-33 38 48 39" />
        <path d="M567 65h66l-22-11h-22ZM556 96h88l-30-12h-28Z" fill="#31495e" />
        <path d="M567 65v10m66-10v10m-77 21v10m88-10v10" strokeWidth="5" stroke={!grid ? "#87afbc" : importing ? "var(--import)" : "var(--export)"} />
        <path d="M633 75q43 19 86-4M644 106q41 16 75 1M567 75q-58 25-122-9M556 106q-45 17-111-7" strokeWidth="1.5" opacity=".58" />
      </g>
    </svg>
  );
}
