import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../../app/AuthContext';
import { ErrorBanner } from '../../components/ErrorBanner';
import { QrScannerPanel } from '../../components/QrScannerPanel';
import { BinStatusText } from '../../components/StatusText';
import { CATEGORY_LABELS } from '../../constants/waste';
import { onboardingService } from '../../services/onboardingService';
import type { CollectorMembership, PublicBin } from '../../types/api';
import { RoleLoginPanel } from '../auth/RoleLoginPanel';

export function CollectorAccess() {
  const { user } = useAuth();
  const collectorId = user?.role === 'COLLECTOR' ? user.id : null;
  const [membership, setMembership] = useState<CollectorMembership>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [bin, setBin] = useState<PublicBin>();
  const [scanError, setScanError] = useState<unknown>(null);
  const [scanning, setScanning] = useState(false);

  const refresh = useCallback(async () => {
    if (!collectorId) return;
    setLoading(true);
    setError(null);
    try {
      setMembership(await onboardingService.getMembership());
    } catch (failure) {
      setError(failure);
    } finally {
      setLoading(false);
    }
  }, [collectorId]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function resolveBin(token: string) {
    setScanning(true);
    setScanError(null);
    setBin(undefined);
    try {
      setBin(await onboardingService.resolveWorkspaceBin(token));
    } catch (failure) {
      setScanError(failure);
    } finally {
      setScanning(false);
    }
  }

  if (!collectorId) return <RoleLoginPanel requiredRole="COLLECTOR" />;

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <p className="text-sm text-slate-600">{membership?.workspace_name ?? 'Collector workspace'}</p>
        <h1 className="text-xl font-semibold text-slate-900" aria-live="polite">
          {loading ? 'Checking access…' : membership?.status === 'PENDING' ? 'Waiting for admin approval'
            : membership?.status === 'DECLINED' ? 'Request declined'
              : membership?.status === 'APPROVED' ? 'Collector account active' : 'Collector access'}
        </h1>
        {membership?.status === 'PENDING' && <p className="text-sm text-slate-600">
          Your request was sent to your workspace admin. Refresh after they review it.
        </p>}
        {membership?.status === 'DECLINED' && <p className="text-sm text-slate-600">
          Contact your workspace admin if you believe this was a mistake.
        </p>}
        {membership?.status !== 'APPROVED' && <button type="button" disabled={loading} onClick={() => void refresh()}
          className="rounded-md border border-slate-200 px-3 py-2 text-sm font-medium disabled:opacity-50">
          Refresh status
        </button>}
        <ErrorBanner error={error} onDismiss={() => setError(null)} title="Could not check collector access" />
      </section>
      {membership?.status === 'APPROVED' && (
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
          <QrScannerPanel title="Look up a workspace bin" onResolve={resolveBin} isResolving={scanning} />
          <ErrorBanner error={scanError} title="Bin lookup failed" />
          {bin && <div className="rounded-md bg-slate-100 p-3 text-sm">
            <p className="font-semibold">{bin.bin_code} · {CATEGORY_LABELS[bin.category_code]}</p>
            <p>{bin.zone_name}</p>
            <BinStatusText status={bin.status} />
          </div>}
        </section>
      )}
    </div>
  );
}
