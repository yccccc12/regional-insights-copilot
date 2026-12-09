const BUBBLES = [
  { x: 90, y: 700, r: 46 },
  { x: 210, y: 610, r: 22 },
  { x: 330, y: 720, r: 14 },
  { x: 150, y: 500, r: 10 },
  { x: 430, y: 640, r: 34 },
  { x: 520, y: 520, r: 18 },
  { x: 300, y: 470, r: 60 },
  { x: 90, y: 360, r: 26 },
  { x: 440, y: 380, r: 12 },
  { x: 220, y: 300, r: 16 },
  { x: 520, y: 270, r: 40 },
  { x: 350, y: 200, r: 8 },
  { x: 120, y: 190, r: 36 },
  { x: 460, y: 110, r: 14 },
  { x: 250, y: 90, r: 24 },
  { x: 60, y: 60, r: 8 },
];

/** Fizz bubbles rising across the red background. Decorative only. */
export function SodaIllustration() {
  return (
    <svg
      viewBox="0 0 600 800"
      className="h-[min(86vh,720px)] w-auto"
      fill="none"
    >
      {BUBBLES.map((bubble) => (
        <g key={`${bubble.x}-${bubble.y}`}>
          <circle
            cx={bubble.x}
            cy={bubble.y}
            r={bubble.r}
            stroke="white"
            strokeOpacity={0.6}
            strokeWidth={3}
          />
          {/* small highlight, like light on a real bubble */}
          <path
            d={`M ${bubble.x - bubble.r * 0.55} ${bubble.y - bubble.r * 0.2} A ${bubble.r * 0.6} ${bubble.r * 0.6} 0 0 1 ${bubble.x - bubble.r * 0.2} ${bubble.y - bubble.r * 0.55}`}
            stroke="white"
            strokeOpacity={0.9}
            strokeWidth={3}
            strokeLinecap="round"
          />
        </g>
      ))}
    </svg>
  );
}
