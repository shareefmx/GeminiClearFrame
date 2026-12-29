import { Card } from '../components/Card';

export function HistoryPage() {
  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">History</h1>
          <p className="page-description">
            Search, sort, filter, export JSON reports, or delete persisted inspection jobs.
          </p>
        </div>
      </div>
      <Card title="Inspection History" subtitle="SQLite-backed job records">
        <p style={{ margin: 0, color: 'var(--muted)' }}>
          No inspection jobs yet. Full search, pagination, and confirmed deletion will be connected in Phase 5.
        </p>
      </Card>
    </>
  );
}
