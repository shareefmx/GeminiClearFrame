import type { ReactNode } from 'react';

interface StatCardProps {
  label: string;
  value: string | number;
  note?: string;
  icon?: ReactNode;
}

export function StatCard({ label, value, note, icon }: StatCardProps) {
  return (
    <div className="card stat-card">
      <div className="stat-label">
        <span>{label}</span>
        {icon}
      </div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}
