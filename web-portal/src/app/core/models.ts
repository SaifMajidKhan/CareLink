// Typed shapes of every API response the portal uses.
// Source of truth: backend/app/main.py and backend/app/schemas.py (Saleem's FastAPI).

export type Role = 'patient' | 'caregiver' | 'coordinator' | 'admin';
export type PortalRole = 'caregiver' | 'coordinator' | 'admin';
export type Condition = '' | 'hypertension' | 'diabetes' | 'both';

export interface User {
  id: string;
  name: string;
  role: Role;
  condition: Condition | null;
}

export interface LoginResponse {
  token: string;
  user: User;
}

export type ConnectionState = 'pending' | 'active' | 'declined' | 'removed';

export interface Connection {
  id: string;
  patient: string;
  caregiver: string;
  state: ConnectionState;
  patient_name: string;
  caregiver_name: string;
  caregiver_role: Role;
}

export interface Schedule {
  id: string;
  version: number;
  received_at: string;
  name: string;
  instructions: string;
  times: string[];
  start: string;
  end: string | null;
  timezone: string;
}

export type DoseStatus = 'taken' | 'skipped' | 'not_confirmed' | 'upcoming';

export interface DoseReport {
  id: string;
  version: number;
  received_at: string;
  outcome: 'taken' | 'skipped';
  taken_at: string | null;
  recorded_at: string;
  approximate: boolean;
  reason: string;
}

export interface Dose {
  key: string;
  schedule_id: string;
  day: string;
  time: string;
  name: string;
  instructions: string;
  timezone: string;
  scheduled_at: string;
  report: DoseReport | null;
  status: DoseStatus;
}

export interface AdherenceSummary {
  taken: number;
  skipped: number;
  not_confirmed: number;
  expected: number;
  reporting_coverage: number | null;
  received_at: string;
  ml: { status: string; reason: string };
  definition: string;
}

export interface Reading {
  id: string;
  version: number;
  received_at: string;
  kind: 'blood_pressure' | 'glucose';
  value: number;
  secondary: number | null;
  unit: 'mmHg' | 'mg/dL' | 'mmol/L';
  measured_at: string;
}

export interface Alert {
  id: string;
  day: string;
  message: string;
  acknowledged: boolean;
  report_id: string;
}

export interface Note {
  id: string;
  version: number;
  received_at: string;
  text: string;
  author: string;
  connection_id: string;
}

export interface Account {
  id: string;
  name: string;
  role: Role;
  enabled: boolean;
}

export interface AuditEntry {
  id: string;
  actor: string;
  action: string;
  target: string;
  at: string;
}

export interface SyntheticExample {
  is_synthetic: boolean;
  sample: Record<string, number>;
  score: number;
  threshold: number;
  class_at_threshold: number;
  model_sha256: string;
  validation: Record<string, unknown>;
  warning: string;
}
