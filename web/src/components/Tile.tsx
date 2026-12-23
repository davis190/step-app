import type { ReactNode } from "react";

export default function Tile({ label, value, note, swatch }: {
  label: string; value: ReactNode; note?: ReactNode; swatch?: string;
}) {
  return (
    <div className="tile">
      <div className="tile-label">
        {swatch && <span className="swatch" style={{ background: swatch }} aria-hidden="true" />}
        {label}
      </div>
      <div className="tile-value">{value}</div>
      {note && <div className="tile-note">{note}</div>}
    </div>
  );
}
