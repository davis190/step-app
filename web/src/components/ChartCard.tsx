import { useState, type ReactNode } from "react";

export interface TableSpec { columns: string[]; rows: (string | number)[][] }

/** Title, subtitle, the chart, and a table view of the same numbers (every value reachable without hover). */
export default function ChartCard({ title, sub, table, controls, children }: {
  title: string; sub?: ReactNode; table: TableSpec; controls?: ReactNode; children: ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);
  return (
    <section className="card chart-card">
      <div className="card-head">
        <div>
          <h2>{title}</h2>
          {sub && <p className="sub">{sub}</p>}
        </div>
        <div className="card-actions">
          {controls}
          <button className="ghost small" aria-pressed={showTable} onClick={() => setShowTable((s) => !s)}>
            {showTable ? "Chart" : "Table"}
          </button>
        </div>
      </div>
      {showTable ? (
        <div className="table-wrap">
          <table className="data">
            <thead><tr>{table.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>
              {table.rows.map((r, i) => (
                <tr key={i}>{r.map((c, j) => <td key={j}>{typeof c === "number" ? c.toLocaleString("en-US") : c}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : children}
    </section>
  );
}
