import { useCallback, useEffect, useState } from 'react';
import { Copy, RefreshCw } from 'lucide-react';
import { ErrorBanner } from '../../components/ErrorBanner';
import { onboardingService } from '../../services/onboardingService';
import type { CollectorApprovalStatus, CollectorRequest } from '../../types/api';

export function CollectorRequests() {
  const [workspace, setWorkspace] = useState<Awaited<ReturnType<typeof onboardingService.getWorkspace>>>();
  const [requests, setRequests] = useState<CollectorRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState<string>();
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [profile, queue] = await Promise.all([
        onboardingService.getWorkspace(),
        onboardingService.listRequests(),
      ]);
      setWorkspace(profile);
      setRequests(queue.items);
    } catch (failure) {
      setError(failure);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function decide(collectorId: string, status: Exclude<CollectorApprovalStatus, 'PENDING'>) {
    setError(null);
    setPending(collectorId);
    try {
      const result = await onboardingService.decideRequest(collectorId, status);
      setRequests((items) => items.map((item) => item.collector_id === collectorId
        ? { ...item, status: result.status }
        : item));
    } catch (failure) {
      setError(failure);
    } finally {
      setPending(undefined);
    }
  }

  const code = workspace?.join_code.match(/.{4}/g)?.join('-');

  return (
    <section className="space-y-4 rounded-xl border border-emerald-100 bg-white p-5 shadow-sm" aria-labelledby="collector-requests">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="collector-requests" className="font-semibold text-slate-900">Collector access</h2>
          {workspace && <p className="text-sm text-slate-600">{workspace.workspace_name}</p>}
        </div>
        <button type="button" onClick={() => void refresh()} disabled={loading || Boolean(pending)}
          className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-xs font-medium disabled:opacity-50">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh requests
        </button>
      </div>

      {code && (
        <div className="space-y-2 rounded-lg bg-emerald-50 p-3">
          <p className="text-sm text-emerald-950">Share this admin code with your collectors so they can request access.</p>
          <div className="flex flex-wrap items-center gap-3">
            <code className="font-mono text-sm font-semibold text-emerald-950">{code}</code>
            <button type="button" onClick={() => {
              void navigator.clipboard.writeText(code).then(
                () => setCopied(true),
                () => setError(new Error('Copy the displayed code manually.')),
              );
            }} className="inline-flex items-center gap-1.5 rounded-md border border-emerald-200 bg-white px-2.5 py-1.5 text-xs font-medium text-emerald-900">
              <Copy className="h-3.5 w-3.5" aria-hidden="true" /> {copied ? 'Copied' : 'Copy code'}
            </button>
          </div>
        </div>
      )}

      <ErrorBanner error={error} onDismiss={() => setError(null)} title="Collector access update failed" />
      {loading && <p role="status" className="text-sm text-slate-500">Loading requests…</p>}
      {!loading && !error && requests.length === 0 && <p className="text-sm text-slate-500">No collector requests yet.</p>}
      <ul className="divide-y divide-slate-100">
        {requests.map((item) => (
          <li key={item.collector_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="break-words text-sm font-semibold text-slate-900">{item.display_name}</p>
              <p className="break-all text-xs text-slate-600">{item.email}</p>
            </div>
            {item.status === 'PENDING' ? (
              <div className="flex flex-wrap gap-2">
                <button type="button" aria-label={`Approve ${item.display_name}`} disabled={loading || Boolean(pending)}
                  onClick={() => void decide(item.collector_id, 'APPROVED')}
                  className="rounded-md bg-emerald-700 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">Approve</button>
                <button type="button" aria-label={`Decline ${item.display_name}`} disabled={loading || Boolean(pending)}
                  onClick={() => void decide(item.collector_id, 'DECLINED')}
                  className="rounded-md border border-slate-200 px-3 py-2 text-xs font-medium disabled:opacity-50">Decline</button>
              </div>
            ) : (
              <p className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                {item.status === 'APPROVED' ? 'Approved' : 'Declined'}
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
