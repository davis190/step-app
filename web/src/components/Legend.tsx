export interface LegendItem { name: string; color: string; kind?: "line" | "rect" | "dash" }

export default function Legend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="legend">
      {items.map((it) => (
        <li key={it.name}>
          <svg width="16" height="10" aria-hidden="true">
            {it.kind === "rect"
              ? <rect x="2" y="1" width="12" height="8" rx="2" fill={it.color} />
              : <line x1="1" x2="15" y1="5" y2="5" stroke={it.color} strokeWidth="2" strokeLinecap="round"
                  strokeDasharray={it.kind === "dash" ? "4 3" : undefined} />}
          </svg>
          {it.name}
        </li>
      ))}
    </ul>
  );
}
