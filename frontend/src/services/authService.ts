import { ENV_CONFIG } from '../config/env';
import { registerLocalCitizen } from '../mocks/mockApi';
import type { AnonymousSession, AuthResponse, Health, LoginRequest, Me, RegisterRequest } from '../types/api';
import { apiRequest, setStoredAccessToken } from './apiClient';

export const authService = {
  getHealth(): Promise<Health> {
    return apiRequest<Health>('/health', { method: 'GET', auth: 'none' });
  },

  createAnonymousSession(): Promise<AnonymousSession> {
    return apiRequest<AnonymousSession>('/auth/anonymous-sessions', {
      method: 'POST',
      auth: 'none',
    });
  },

  async login(payload: LoginRequest): Promise<Me> {
    const result = await apiRequest<Me | AuthResponse>('/auth/login', {
      method: 'POST',
      body: payload,
      auth: 'none',
    });
    if (ENV_CONFIG.defaultUseMockApi && 'access_token' in result) {
      setStoredAccessToken(result.access_token);
    }
    return result;
  },

  async register(payload: RegisterRequest): Promise<Me> {
    if (ENV_CONFIG.defaultUseMockApi) {
      await registerLocalCitizen(payload.email, payload.password);
      return authService.login(payload);
    }
    const { role, ...details } = payload;
    const path = role === 'CITIZEN' ? '/auth/register' : `/auth/register/${role.toLowerCase()}`;
    return apiRequest<Me>(path, { method: 'POST', body: details, auth: 'none' });
  },

  async logout(): Promise<void> {
    if (ENV_CONFIG.defaultUseMockApi) {
      setStoredAccessToken(null);
      return;
    }
    await apiRequest<void>('/auth/logout', { method: 'POST', auth: 'none' });
  },

  getMe(): Promise<Me> {
    return apiRequest<Me>('/me', { method: 'GET', auth: 'bearer' });
  },
};
