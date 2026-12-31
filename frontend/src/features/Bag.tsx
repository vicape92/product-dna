import { useId } from "react";

export const silhouette =
  "M0 34 H26 V24 C26 -8 74 -8 74 24 V34 H100 L94 96 Q94 100 89 100 H11 Q6 100 6 96Z M31 34 V24 C31 -1.33 69 -1.33 69 24 V34Z";
const colors = [
  "#80402a",
  "#303330",
  "#a19983",
  "#be692e",
  "#594035",
  "#736a4a",
  "#5a2631",
  "#a86436",
];

export function Bag({ index }: { index: number }) {
  const id = useId();
  const color = colors[index % colors.length];
  return (
    <svg viewBox="0 0 100 100" aria-hidden="true" className="bag">
      <defs>
        <linearGradient id={id + "body"} x2=".95" y2=".35">
          <stop stopColor="#000" stopOpacity=".33" />
          <stop offset=".04" stopColor="#fff" stopOpacity=".12" />
          <stop offset=".09" stopColor="#000" stopOpacity=".09" />
          <stop offset=".22" stopColor="#fff" stopOpacity=".22" />
          <stop offset=".58" stopColor="#fff" stopOpacity=".04" />
          <stop offset=".84" stopColor="#000" stopOpacity=".11" />
          <stop offset=".93" stopColor="#fff" stopOpacity=".16" />
          <stop offset="1" stopOpacity=".4" />
        </linearGradient>
        <linearGradient id={id + "shade"} x1="0" x2="0" y2="1">
          <stop stopOpacity=".3" />
          <stop offset=".05" stopColor="#fff" stopOpacity=".15" />
          <stop offset=".3" stopOpacity="0" />
          <stop offset=".86" stopOpacity=".02" />
          <stop offset=".95" stopOpacity=".14" />
          <stop offset="1" stopOpacity=".49" />
        </linearGradient>
        <filter id={id + "grain"}>
          <feTurbulence
            baseFrequency="1.55"
            type="fractalNoise"
            numOctaves="3"
            stitchTiles="stitch"
          />
        </filter>
        <clipPath id={id + "mask"}>
          <path d={silhouette} clipRule="evenodd" />
        </clipPath>
      </defs>
      <path d={silhouette} fillRule="evenodd" fill={color} />
      <g clipPath={"url(#" + id + "mask)"}>
        <rect width="100" height="100" fill={"url(#" + id + "body)"} />
        <rect y="34" width="100" height="66" fill={"url(#" + id + "shade)"} />
        <rect
          width="100"
          height="100"
          filter={"url(#" + id + "grain)"}
          opacity=".37"
          style={{ mixBlendMode: "soft-light" }}
        />
        <g fill="none" stroke="#1b0f09" strokeWidth=".55" opacity=".62">
          <path d="M0 34 H100 M3 34 L10 100 M97 34 L90 100 M31 34 V24 C31 -1.33 69 -1.33 69 24 V34" />
          <path
            d="M0 36 H100 M5 34 L12 100 M95 34 L88 100 M27 34 V24 C27 -7 73 -7 73 24 V34"
            stroke="#fff4dd"
            strokeDasharray=".6 .48"
            strokeWidth=".26"
          />
        </g>
      </g>
      {[26, 69].map((x) => (
        <g key={x}>
          <path
            d={`M${x} 32 v15 l2.5 2 2.5-2 V32`}
            fill={color}
            stroke="#2d160e"
            strokeWidth=".35"
          />
          <circle cx={x + 2.5} cy="38" r="1.2" fill="#6a4825" />
          <circle cx={x + 2.5} cy="37.6" r="1" fill="#f3cf87" />
        </g>
      ))}
      <path d="M47 48h6m-5 1h4" stroke="#eac689" strokeWidth=".45" />
    </svg>
  );
}
