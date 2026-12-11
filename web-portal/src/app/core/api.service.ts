import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { APP_CONFIG } from './config';
import {
  Account, AdherenceSummary, Alert, AuditEntry, Connection, Dose, LoginResponse,
  Note, Reading, Schedule, SyntheticExample, User,
} from './models';

// Every call to the CareLink API lives here, one method per endpoint.
// Components never build URLs themselves.
@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = APP_CONFIG.apiBaseUrl;

  private get<T>(path: string, params?: Record<string, string>): Promise<T> {
    return firstValueFrom(this.http.get<T>(this.base + path, { params: new HttpParams({ fromObject: params ?? {} }) }));
  }

  private post<T>(path: string, body: unknown = {}): Promise<T> {
    return firstValueFrom(this.http.post<T>(this.base + path, body));
  }

  private put<T>(path: string, body: unknown): Promise<T> {
    return firstValueFrom(this.http.put<T>(this.base + path, body));
  }

  // Auth
  login(email: string, password: string) { return this.post<LoginResponse>('/auth/login', { email, password }); }
  register(name: string, email: string, password: string) {
    return this.post<LoginResponse>('/auth/register', { name, email, password, role: 'caregiver' });
  }
  logout() { return this.post<{ signed_out: boolean }>('/auth/logout'); }
  // Ends a session we never stored (used when a patient tries to sign in to the portal).
  logoutToken(token: string) {
    return firstValueFrom(this.http.post(this.base + '/auth/logout', {}, { headers: { Authorization: `Bearer ${token}` } }));
  }
  me() { return this.get<User>('/me'); }

  // Connections (caregiver or coordinator <-> patient)
  connections() { return this.get<Connection[]>('/connections'); }
  requestConnection(patientId: string) { return this.post<{ id: string; state: string }>('/connections', { patient_id: patientId }); }
  leaveConnection(connectionId: string) { return this.post<{ state: string }>(`/connections/${connectionId}`, { action: 'leave' }); }

  // One patient's records (needs an active connection)
  profile(patientId: string) { return this.get<User>(`/patients/${patientId}/profile`); }
  schedules(patientId: string) { return this.get<Schedule[]>(`/patients/${patientId}/schedules`); }
  doses(patientId: string, start: string, end: string) { return this.get<Dose[]>(`/patients/${patientId}/doses`, { start, end }); }
  summary(patientId: string, start: string, end: string) {
    return this.get<AdherenceSummary>(`/patients/${patientId}/summary`, { start, end });
  }
  readings(patientId: string) { return this.get<Reading[]>(`/patients/${patientId}/readings`); }

  // Alerts and notes belong to a connection
  alerts(connectionId: string) { return this.get<Alert[]>(`/connections/${connectionId}/alerts`); }
  acknowledge(connectionId: string, reportId: string) {
    return this.post<{ acknowledged: boolean }>(`/connections/${connectionId}/alerts/${reportId}/ack`);
  }
  notes(connectionId: string) { return this.get<Note[]>(`/connections/${connectionId}/notes`); }
  addNote(connectionId: string, text: string) { return this.post<Note>(`/connections/${connectionId}/notes`, { text }); }

  // Admin
  accounts() { return this.get<Account[]>('/admin/accounts'); }
  setAccountEnabled(accountId: string, enabled: boolean) {
    return this.put<{ enabled: boolean }>(`/admin/accounts/${accountId}`, { enabled });
  }
  assignCoordinator(patientId: string, coordinatorId: string) {
    return this.post<{ id: string; state: string; message: string }>('/admin/assignments', {
      patient_id: patientId, coordinator_id: coordinatorId,
    });
  }
  activity() { return this.get<AuditEntry[]>('/admin/activity'); }

  // Research (synthetic model only)
  syntheticExample() { return this.get<SyntheticExample>('/research/synthetic-example'); }
}
