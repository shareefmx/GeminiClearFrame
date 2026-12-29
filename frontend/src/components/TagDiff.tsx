import type { TagDiffItem } from '../lib/schemas';

export function TagDiff({ diff }: { diff: TagDiffItem[] }) {
  if (diff.length === 0) {
    return (
      <p style={{ margin: 0, fontSize: 12.5, color: 'var(--muted)' }}>
        No matching personal tags were present in the selected categories; output copy verified.
      </p>
    );
  }

  return (
    <div
      style={{
        overflowX: 'auto',
        border: '1px solid var(--border)',
        borderRadius: 10,
      }}
    >
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
        <thead>
          <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--muted)' }}>
            <th style={{ padding: '7px 8px' }}>Tag</th>
            <th style={{ padding: '7px 8px' }}>Before</th>
            <th style={{ padding: '7px 8px' }}>After</th>
            <th style={{ padding: '7px 8px' }}>Status</th>
          </tr>
        </thead>
        <tbody>
          {diff.map((row) => (
            <tr key={row.tag} style={{ borderBottom: '1px solid var(--border)' }}>
              <td className="mono" style={{ padding: '6px 8px', fontWeight: 600 }}>
                {row.tag}
              </td>
              <td className="mono" style={{ padding: '6px 8px', color: 'var(--muted)', wordBreak: 'break-word' }}>
                {row.before ?? '—'}
              </td>
              <td className="mono" style={{ padding: '6px 8px', wordBreak: 'break-word' }}>
                {row.after ?? '(removed)'}
              </td>
              <td style={{ padding: '6px 8px' }}>
                <span
                  className={`badge ${row.status === 'removed' ? 'badge-success' : 'badge-neutral'}`}
                >
                  {row.status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
