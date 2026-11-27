import type { CollectorApprovalStatus, CollectorMembership, CollectorRequest, PublicBin } from '../types/api';
import { apiRequest } from './apiClient';

export const onboardingService = {
  getWorkspace() {
    return apiRequest<{ workspace_name: string; join_code: string }>('/admin/workspace');
  },
  listRequests() {
    return apiRequest<{ items: CollectorRequest[] }>('/admin/collector-requests');
  },
  decideRequest(collectorId: string, status: Exclude<CollectorApprovalStatus, 'PENDING'>) {
    return apiRequest<{ status: CollectorApprovalStatus }>(`/admin/collector-requests/${encodeURIComponent(collectorId)}`, {
      method: 'PATCH',
      body: { status },
    });
  },
  getMembership() {
    return apiRequest<CollectorMembership>('/collector/membership');
  },
  resolveWorkspaceBin(qrToken: string) {
    return apiRequest<PublicBin>('/collector/bins/resolve', {
      method: 'POST',
      body: { qr_token: qrToken },
    });
  },
};
