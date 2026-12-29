import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { ColumnDef, SortingState } from '@tanstack/react-table';
import { Download, ExternalLink, Search, Trash2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/Button';
import { Card } from '../components/Card';
import { DataTable } from '../components/DataTable';
import { Modal } from '../components/Modal';
import { VerdictBadge } from '../components/VerdictBadge';
import { deleteJob, fetchHistory } from '../lib/api';
import type { HistoryItem, VerdictType } from '../lib/schemas';

export function HistoryPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [verdict, setVerdict] = useState<VerdictType | ''>('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'created_at', desc: true },
  ]);
  const [deleteTarget, setDeleteTarget] = useState<HistoryItem | null>(null);

  const sortBy = (sorting[0]?.id as 'created_at' | 'filename' | 'size' | 'verdict') ?? 'created_at';
  const sortDir = sorting[0]?.desc ? 'desc' : 'asc';

  const historyQuery = useQuery({
    queryKey: ['history', { search, verdict, dateFrom, dateTo, sortBy, sortDir, page }],
    queryFn: () =>
      fetchHistory({
        search: search || undefined,
        verdict,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 10,
      }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteJob(id),
    onSuccess: () => {
      setDeleteTarget(null);
      void queryClient.invalidateQueries({ queryKey: ['history'] });
    },
  });

  const columns = useMemo<ColumnDef<HistoryItem, unknown>[]>(
    () => [
      {
        accessorKey: 'id',
        header: 'ID',
        enableSorting: false,
        cell: ({ row }) => (
          <span className="mono" title={row.original.id}>
            {row.original.id.slice(0, 8)}
          </span>
        ),
      },
      {
        accessorKey: 'filename',
        header: 'File',
        cell: ({ row }) => (
          <div>
            <Link
              to={`/inspect?jobId=${encodeURIComponent(row.original.id)}`}
              style={{ fontWeight: 600, color: 'var(--accent)' }}
            >
              {row.original.filename}
            </Link>
            <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{row.original.mime}</div>
          </div>
        ),
      },
      {
        accessorKey: 'sha256',
        header: 'SHA-256',
        enableSorting: false,
        cell: ({ row }) => (
          <span className="mono" title={row.original.sha256}>
            {row.original.sha256.slice(0, 14)}…
          </span>
        ),
      },
      {
        accessorKey: 'verdict',
        header: 'Verdict',
        cell: ({ row }) =>
          row.original.verdict ? (
            <VerdictBadge verdict={row.original.verdict} />
          ) : (
            <span className="badge badge-neutral">{row.original.status}</span>
          ),
      },
      {
        accessorKey: 'created_at',
        header: 'Date',
        cell: ({ row }) => (
          <span className="mono" style={{ fontSize: 12 }}>
            {new Date(row.original.created_at).toLocaleString()}
          </span>
        ),
      },
      {
        id: 'actions',
        header: 'Actions',
        enableSorting: false,
        cell: ({ row }) => (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <Link to={`/inspect?jobId=${encodeURIComponent(row.original.id)}`}>
              <Button aria-label={`Inspect ${row.original.filename}`}>
                <ExternalLink size={14} aria-hidden="true" />
              </Button>
            </Link>
            <a
              href={`/api/jobs/${encodeURIComponent(row.original.id)}/report`}
              download
              className="btn"
              aria-label={`Export JSON report for ${row.original.filename}`}
            >
              <Download size={14} aria-hidden="true" />
              <span>JSON</span>
            </a>
            <Button
              aria-label={`Delete ${row.original.filename}`}
              onClick={() => setDeleteTarget(row.original)}
            >
              <Trash2 size={14} aria-hidden="true" />
            </Button>
          </div>
        ),
      },
    ],
    [],
  );

  const items = historyQuery.data?.items ?? [];
  const total = historyQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / 10));

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">History</h1>
          <p className="page-description">
            Search, filter, sort, export JSON reports, or delete persisted inspection jobs.
          </p>
        </div>
      </div>

      <Card>
        <div
          style={{
            display: 'flex',
            gap: 10,
            flexWrap: 'wrap',
            marginBottom: 14,
            alignItems: 'center',
          }}
        >
          <div style={{ position: 'relative', flex: '1 1 220px' }}>
            <Search
              size={15}
              aria-hidden="true"
              style={{
                position: 'absolute',
                left: 10,
                top: '50%',
                transform: 'translateY(-50%)',
                color: 'var(--muted)',
              }}
            />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search filename or SHA-256..."
              aria-label="Search filename or SHA-256"
              style={{
                width: '100%',
                height: 38,
                padding: '0 12px 0 32px',
                borderRadius: 9,
                border: '1px solid var(--border)',
                background: 'var(--surface)',
                color: 'var(--text)',
                font: 'inherit',
              }}
            />
          </div>

          <select
            value={verdict}
            onChange={(e) => {
              setVerdict(e.target.value as VerdictType | '');
              setPage(1);
            }}
            aria-label="Filter by verdict"
            style={{
              height: 38,
              padding: '0 10px',
              borderRadius: 9,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              font: 'inherit',
            }}
          >
            <option value="">All verdicts</option>
            <option value="ai_generated">AI generated</option>
            <option value="ai_edited">AI edited</option>
            <option value="likely_ai_generated">Likely AI generated</option>
            <option value="could_not_verify">Could not verify</option>
            <option value="no_markers_found">No AI markers found</option>
          </select>

          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            aria-label="From date"
            style={{
              height: 38,
              padding: '0 10px',
              borderRadius: 9,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              font: 'inherit',
            }}
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            aria-label="To date"
            style={{
              height: 38,
              padding: '0 10px',
              borderRadius: 9,
              border: '1px solid var(--border)',
              background: 'var(--surface)',
              color: 'var(--text)',
              font: 'inherit',
            }}
          />
        </div>

        {historyQuery.isLoading ? (
          <p style={{ color: 'var(--muted)' }}>Loading inspection history...</p>
        ) : historyQuery.isError ? (
          <div role="alert" className="honest-notice">
            Failed to load history from backend.
          </div>
        ) : (
          <DataTable
            data={items}
            columns={columns}
            sorting={sorting}
            onSortingChange={(next) => {
              setSorting(next);
              setPage(1);
            }}
            emptyMessage="No inspection records match the current filters."
          />
        )}

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginTop: 14,
            fontSize: 12.5,
            color: 'var(--muted)',
          }}
        >
          <span>
            Showing page {page} of {totalPages} ({total} total)
          </span>
          <div style={{ display: 'flex', gap: 8 }}>
            <Button disabled={page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>
              Previous
            </Button>
            <Button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </Button>
          </div>
        </div>
      </Card>

      <Modal
        open={Boolean(deleteTarget)}
        title="Confirm deletion"
        onClose={() => setDeleteTarget(null)}
      >
        <p style={{ marginTop: 0 }}>
          Delete inspection record and stored files for{' '}
          <strong className="mono">{deleteTarget?.filename}</strong>? This action cannot be undone.
        </p>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <Button onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button
            variant="danger"
            disabled={deleteMutation.isPending}
            onClick={() => {
              if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
            }}
          >
            {deleteMutation.isPending ? 'Deleting...' : 'Confirm delete'}
          </Button>
        </div>
      </Modal>
    </>
  );
}
