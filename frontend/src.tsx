import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type Certificate = {
  id: number; serial: string; learner: string; course: string;
  issued_local: string; status: 'ACTIVE' | 'REVOKED';
};
type Course = { id: number; title: string };
type CertificatePage = { items: Certificate[]; total: number; limit: number };
type AuditEvent = { id: number; actor: string; serial: string; action: string; occurred_at: string };
type Outcome = { learner_id: number; learner: string; status: string; reason?: string };
type Operation = { operation_id: string; outcomes: Outcome[] };

async function request(url: string, actor: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers);
  headers.set('X-Admin', actor);
  const response = await fetch(url, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return response;
}

function message(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

function App() {
  const [actor, setActor] = useState('alice@east.test');
  return <div className="shell">
    <header className="top">
      <strong>Certificate Admin Console</strong>
      <label>Administrator
        <select value={actor} onChange={event => setActor(event.target.value)}>
          <option value="alice@east.test">East · Alice</option>
          <option value="bob@west.test">West · Bob</option>
        </select>
      </label>
    </header>
    <Console key={actor} actor={actor} />
  </div>;
}

function Console({ actor }: { actor: string }) {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('date');
  const [direction, setDirection] = useState('desc');
  const [page, setPage] = useState(1);
  const [list, setList] = useState<CertificatePage>();
  const [listError, setListError] = useState('');
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [courses, setCourses] = useState<Course[]>([]);
  const [course, setCourse] = useState('');
  const [courseError, setCourseError] = useState('');
  const [operation, setOperation] = useState<Operation>();
  const [issueError, setIssueError] = useState('');
  const [issuing, setIssuing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState('');
  const [detailId, setDetailId] = useState<number>();
  const [detail, setDetail] = useState<Certificate>();
  const [detailError, setDetailError] = useState('');
  const [revoking, setRevoking] = useState(false);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [auditError, setAuditError] = useState('');
  const pendingIssue = useRef(false);
  const retry = useRef<{ course: string; key: string } | null>(null);
  const filters = new URLSearchParams({ q: query, sort, direction }).toString();

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setListError('');
    request(`/api/certificates?${filters}&page=${page}`, actor, { signal: controller.signal })
      .then(response => response.json()).then(data => {
        if (!controller.signal.aborted) setList(data);
      })
      .catch(error => { if (!controller.signal.aborted) setListError(message(error)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [actor, filters, page, revision]);

  useEffect(() => {
    const controller = new AbortController();
    request('/api/courses', actor, { signal: controller.signal }).then(response => response.json())
      .then(setCourses).catch(error => { if (!controller.signal.aborted) setCourseError(message(error)); });
    return () => controller.abort();
  }, [actor]);

  useEffect(() => {
    const controller = new AbortController();
    setAuditError('');
    request('/api/audit', actor, { signal: controller.signal }).then(response => response.json())
      .then(data => { if (!controller.signal.aborted) setAudit(data); })
      .catch(error => { if (!controller.signal.aborted) setAuditError(message(error)); });
    return () => controller.abort();
  }, [actor, revision]);

  useEffect(() => {
    if (detailId === undefined) return;
    const controller = new AbortController();
    request(`/api/certificates/${detailId}`, actor, { signal: controller.signal })
      .then(response => response.json()).then(data => { if (!controller.signal.aborted) setDetail(data); })
      .catch(error => { if (!controller.signal.aborted) setDetailError(message(error)); });
    return () => controller.abort();
  }, [actor, detailId]);

  async function issue() {
    if (!course || pendingIssue.current) return;
    pendingIssue.current = true;
    setIssuing(true);
    setIssueError('');
    setOperation(undefined);
    const key = retry.current?.course === course ? retry.current.key : crypto.randomUUID();
    retry.current = { course, key };
    try {
      const response = await request('/api/courses/bulk-issue', actor, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
        body: JSON.stringify({ course_id: Number(course) }),
      });
      setOperation(await response.json());
      retry.current = null;
      setPage(1);
      setRevision(value => value + 1);
    } catch (error) {
      setIssueError(message(error));
    } finally {
      pendingIssue.current = false;
      setIssuing(false);
    }
  }

  async function exportCsv() {
    setExporting(true);
    setExportError('');
    try {
      const response = await request(`/api/certificates/export?${filters}`, actor);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = 'certificates.csv';
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setExportError(message(error));
    } finally {
      setExporting(false);
    }
  }

  async function revoke() {
    if (!detail || !window.confirm(`Revoke certificate ${detail.serial}?`)) return;
    setRevoking(true);
    setDetailError('');
    try {
      const response = await request(`/api/certificates/${detail.id}/revoke`, actor, { method: 'POST' });
      setDetail(await response.json());
      setRevision(value => value + 1);
    } catch (error) {
      setDetailError(message(error));
    } finally {
      setRevoking(false);
    }
  }

  const pages = list ? Math.max(1, Math.ceil(list.total / list.limit)) : 1;
  return <main>
    <section className="panel">
      <div className="heading">
        <h1>Certificates</h1>
        <button disabled={exporting} onClick={exportCsv}>{exporting ? 'Preparing CSV…' : 'Export CSV'}</button>
      </div>
      <div className="controls">
        <label className="search">Search
          <input type="search" placeholder="Learner or serial number" maxLength={200} value={query}
            onChange={event => { setQuery(event.target.value); setPage(1); }} />
        </label>
        <label>Sort by
          <select value={sort} onChange={event => { setSort(event.target.value); setPage(1); }}>
            <option value="date">Issue date</option><option value="learner">Learner</option>
            <option value="serial">Serial number</option><option value="course">Course</option>
          </select>
        </label>
        <label>Direction
          <select value={direction} onChange={event => { setDirection(event.target.value); setPage(1); }}>
            <option value="desc">Descending</option><option value="asc">Ascending</option>
          </select>
        </label>
      </div>
      {exportError && <p role="alert">{exportError}</p>}
      {listError ? <p role="alert">{listError} <button onClick={() => setRevision(value => value + 1)}>Retry</button></p>
        : loading ? <p role="status">Loading certificates…</p>
        : !list?.items.length ? <p>No certificates match your search.</p>
        : <div className="table-wrap"><table>
          <thead><tr><th>Learner</th><th>Course</th><th>Serial number</th><th>Issued (local)</th><th>Status</th></tr></thead>
          <tbody>{list.items.map(item => <tr key={item.id}>
            <td>{item.learner}</td><td>{item.course}</td>
            <td><button className="link" onClick={() => {
              setDetail(undefined); setDetailError(''); setDetailId(item.id);
            }} disabled={detailId === item.id}>{item.serial}</button></td>
            <td>{item.issued_local}</td><td><span className={item.status.toLowerCase()}>{item.status}</span></td>
          </tr>)}</tbody>
        </table></div>}
      <div className="pagination">
        <span>{list?.total ?? 0} certificates · Page {page} of {pages}</span>
        <button disabled={loading || page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <button disabled={loading || page >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </section>
    {detailId !== undefined && <section className="panel" aria-label="Certificate details">
      <div className="heading"><h2>Certificate details</h2>
        <button disabled={revoking} onClick={() => setDetailId(undefined)}>Close</button>
      </div>
      {detailError && <p role="alert">{detailError}</p>}
      {!detail && !detailError && <p role="status">Loading certificate…</p>}
      {detail && <>
        <dl><dt>Serial number</dt><dd>{detail.serial}</dd><dt>Learner</dt><dd>{detail.learner}</dd>
          <dt>Course</dt><dd>{detail.course}</dd><dt>Issued (local)</dt><dd>{detail.issued_local}</dd>
          <dt>Status</dt><dd>{detail.status}</dd></dl>
        <button className="danger" disabled={revoking || detail.status === 'REVOKED'} onClick={revoke}>
          {revoking ? 'Revoking…' : 'Revoke certificate'}
        </button>
      </>}
    </section>}
    <section className="panel">
      <h2>Bulk issue</h2>
      <div className="controls">
        <label>Course <select value={course} onChange={event => setCourse(event.target.value)} disabled={issuing}>
          <option value="">Select a course</option>
          {courses.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select></label>
        <button className="primary" disabled={!course || issuing} onClick={issue}>
          {issuing ? 'Issuing certificates…' : 'Issue certificates'}
        </button>
      </div>
      {courseError && <p role="alert">{courseError}</p>}
      {issueError && <p role="alert">{issueError}</p>}
      {operation && <>
        <p role="status">Operation complete · {operation.outcomes.length} learners</p>
        <ul>{operation.outcomes.map(outcome => <li key={outcome.learner_id}>
          <strong>{outcome.learner}</strong> · {outcome.status}{outcome.reason && ` · ${outcome.reason}`}
        </li>)}</ul>
      </>}
    </section>
    <section className="panel">
      <h2>Audit log</h2>
      {auditError ? <p role="alert">{auditError}</p> : !audit.length ? <p>No audit events.</p>
        : <div className="table-wrap"><table>
          <thead><tr><th>Action</th><th>Serial number</th><th>Administrator</th><th>Time (UTC)</th></tr></thead>
          <tbody>{audit.map(item => <tr key={item.id}><td>{item.action}</td><td>{item.serial}</td>
            <td>{item.actor}</td><td>{item.occurred_at}</td></tr>)}</tbody>
        </table></div>}
    </section>
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
