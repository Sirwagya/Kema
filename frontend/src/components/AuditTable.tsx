import type { DocumentAudit } from '../types'

function describe(a: DocumentAudit): string[] {
  return Object.entries(a.changes).map(([field, c]) => {
    if (field === 'body') return `content edited (${c.from_chars} → ${c.to_chars} chars)`
    return `${field === 'visibility' ? 'access' : field}: ${c.from ?? '—'} → ${c.to ?? '—'}`
  })
}

export function AuditTable({ rows, showDoc }: { rows: DocumentAudit[]; showDoc?: boolean }) {
  return (
    <table>
      <thead>
        <tr>
          <th>When</th>
          {showDoc && <th>Document</th>}
          <th>Edited by</th>
          <th>Change</th>
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 ? (
          <tr>
            <td colSpan={showDoc ? 4 : 3} className="muted">No edits recorded yet.</td>
          </tr>
        ) : (
          rows.map((a) => (
            <tr key={a.audit_id}>
              <td className="muted">{new Date(a.created_at).toLocaleString()}</td>
              {showDoc && <td><strong>{a.doc_id}</strong></td>}
              <td>{a.actor}</td>
              <td>{describe(a).map((line) => <div key={line}>{line}</div>)}</td>
            </tr>
          ))
        )}
      </tbody>
    </table>
  )
}
