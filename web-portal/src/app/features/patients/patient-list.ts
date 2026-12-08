import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../core/api-error';
import { AdherenceSummary, Connection, Reading } from '../../core/models';
import { lastDays } from '../../core/dates';
import { Icon } from '../../shared/icon';
import { Skeleton } from '../../shared/skeleton';
import { ToastService } from '../../shared/toast';
import { conditionLabel, greeting, initials, timeAgo } from '../../shared/format';
import { WelcomeGuide } from './welcome-guide';

// Everything the dashboard shows for one patient. All values come from the API.
interface PatientCard {
  connection: Connection;
  condition: string | null;
  summary: AdherenceSummary | null;
  openAlerts: number;
  lastBp: Reading | null;
  lastGlucose: Reading | null;
  failed: boolean;
}

// Caregiver / coordinator home: one card per patient with this week's numbers.
@Component({
  selector: 'app-patient-list',
  imports: [RouterLink, FormsModule, DecimalPipe, Icon, Skeleton, WelcomeGuide],
  template: `
    <header class="page-head">
      <div>
        <h1>{{ hello }}, {{ firstName() }}</h1>
        <p class="muted">Here is how your patients did over the last 7 days.</p>
      </div>
      <div class="head-actions">
        <button class="btn" type="button" (click)="load()" [disabled]="loading()"><app-icon name="refresh" [size]="16" />Refresh</button>
        @if (isCaregiver()) {
          <button class="btn btn-primary" type="button" (click)="showConnect.set(!showConnect())"><app-icon name="plus" [size]="16" />Add patient</button>
        }
      </div>
    </header>

    <app-welcome-guide />

    @if (showConnect()) {
      <section class="card connect-card">
        <h2>Connect to a patient</h2>
        <p class="muted small">Ask the patient for the CareLink ID shown in their app. It starts with CL-.</p>
        <form class="inline-form" (ngSubmit)="request()">
          <input type="text" name="patientId" [(ngModel)]="patientId" placeholder="CL-XXXXXXXXXXXXXXXX" maxlength="100" autofocus />
          <button class="btn btn-primary" type="submit" [disabled]="requesting() || !patientId.trim()">
            {{ requesting() ? 'Sending...' : 'Send request' }}
          </button>
        </form>
        @if (requestError()) { <p class="banner banner-error" role="alert">{{ requestError() }}</p> }
      </section>
    }

    @if (error()) {
      <p class="banner banner-error" role="alert">{{ error() }} <button class="link" type="button" (click)="load()">Try again</button></p>
    }

    <div class="kpis">
      <div class="kpi"><span class="kpi-icon"><app-icon name="users" /></span><div><span class="kpi-value">{{ cards().length }}</span><span class="kpi-label">Active patients</span></div></div>
      <div class="kpi kpi-bad"><span class="kpi-icon"><app-icon name="bell" /></span><div><span class="kpi-value">{{ totalAlerts() }}</span><span class="kpi-label">Alerts to review</span></div></div>
      <div class="kpi kpi-good"><span class="kpi-icon"><app-icon name="pill" /></span><div><span class="kpi-value">{{ takenPct() === null ? '-' : (takenPct()! | number: '1.0-0') + '%' }}</span><span class="kpi-label">Doses reported taken</span></div></div>
      <div class="kpi kpi-warn"><span class="kpi-icon"><app-icon name="info" /></span><div><span class="kpi-value">{{ totalNoResponse() }}</span><span class="kpi-label">Doses with no response</span></div></div>
    </div>

    <div class="section-head">
      <h2>Patients <span class="muted small">sorted by alerts to review</span></h2>
      <label class="search">
        <app-icon name="search" [size]="16" />
        <input type="search" name="q" [ngModel]="query()" (ngModelChange)="query.set($event)" placeholder="Search by name or ID" />
      </label>
    </div>

    @if (loading()) {
      <div class="patient-grid">
        @for (i of [1, 2, 3]; track i) { <div class="card"><app-skeleton [rows]="[60, 40, 100, 80]" /></div> }
      </div>
    } @else if (cards().length === 0) {
      <section class="card empty-state">
        <app-icon name="users" [size]="32" />
        <h2>No patients yet</h2>
        <p class="muted">{{ isCaregiver() ? 'Click "Add patient" and enter their CareLink ID. They approve it in the app.' : 'An admin assigns patients to coordinators. They appear here once the patient approves.' }}</p>
      </section>
    } @else {
      <div class="patient-grid">
        @for (c of shown(); track c.connection.id) {
          <a class="patient-card card" [routerLink]="['/patients', c.connection.id]">
            <div class="pc-head">
              <span class="avatar avatar-lg">{{ initialsOf(c.connection.patient_name) }}</span>
              <div class="pc-name">
                <strong>{{ c.connection.patient_name }}</strong>
                <span class="muted small">{{ conditionText(c.condition) }}</span>
              </div>
              @if (c.openAlerts > 0) {
                <span class="pill pill-bad"><app-icon name="bell" [size]="13" />{{ c.openAlerts }}</span>
              } @else {
                <span class="pill pill-good"><app-icon name="check" [size]="13" />Clear</span>
              }
            </div>

            @if (c.failed) {
              <p class="muted small">Could not load this patient's numbers.</p>
            } @else if (c.summary && c.summary.expected > 0) {
              <div class="pc-adherence">
                <div class="pc-row"><span>Doses this week</span><strong>{{ c.summary.taken }} of {{ c.summary.expected }} taken</strong></div>
                <div class="bar bar-thin">
                  <span class="bar-good" [style.width.%]="c.summary.taken / c.summary.expected * 100"></span>
                  <span class="bar-bad" [style.width.%]="c.summary.skipped / c.summary.expected * 100"></span>
                  <span class="bar-warn" [style.width.%]="c.summary.not_confirmed / c.summary.expected * 100"></span>
                </div>
              </div>
            } @else {
              <p class="muted small">No doses were due this week.</p>
            }

            <div class="pc-vitals">
              <div>
                <span class="vital-label"><app-icon name="heart" [size]="13" />Last BP</span>
                @if (c.lastBp) {
                  <strong>{{ c.lastBp.value }}/{{ c.lastBp.secondary }}</strong> <span class="muted tiny">{{ ago(c.lastBp.measured_at) }}</span>
                } @else { <span class="muted small">None</span> }
              </div>
              <div>
                <span class="vital-label"><app-icon name="drop" [size]="13" />Last glucose</span>
                @if (c.lastGlucose) {
                  <strong>{{ c.lastGlucose.value }} {{ c.lastGlucose.unit }}</strong> <span class="muted tiny">{{ ago(c.lastGlucose.measured_at) }}</span>
                } @else { <span class="muted small">None</span> }
              </div>
            </div>
            <span class="pc-open">Open record <app-icon name="arrow" [size]="14" /></span>
          </a>
        } @empty {
          <p class="empty">No patient matches "{{ query() }}".</p>
        }
      </div>
    }

    @if (others().length > 0) {
      <section class="card">
        <h2>Requests and past connections</h2>
        <table class="table">
          <thead><tr><th>Patient</th><th>Patient ID</th><th>Status</th></tr></thead>
          <tbody>
            @for (c of others(); track c.id) {
              <tr>
                <td>{{ c.patient_name }}</td>
                <td class="mono">{{ c.patient }}</td>
                <td><span class="badge" [class.badge-warn]="c.state === 'pending'">{{ c.state === 'pending' ? 'Waiting for patient' : c.state }}</span></td>
              </tr>
            }
          </tbody>
        </table>
      </section>
    }
  `,
})
export class PatientListPage implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);

  protected readonly hello = greeting();
  // Skips titles like "Dr" so the greeting uses the real first name.
  protected readonly firstName = computed(() =>
    (this.auth.user()?.name ?? '').split(/\s+/).find((w) => !/^(dr|mr|mrs|ms|prof)\.?$/i.test(w)) ?? '',
  );
  protected readonly isCaregiver = computed(() => this.auth.role() === 'caregiver');

  protected readonly loading = signal(true);
  protected readonly error = signal('');
  private readonly connections = signal<Connection[]>([]);
  protected readonly cards = signal<PatientCard[]>([]);
  protected readonly query = signal('');

  protected readonly others = computed(() =>
    this.connections().filter((c) => c.caregiver === this.auth.user()?.id && c.state !== 'active'),
  );

  // Sorted so patients with unreviewed alerts come first. This is ordering only, not a risk score.
  protected readonly shown = computed(() => {
    const q = this.query().trim().toLowerCase();
    return this.cards()
      .filter((c) => !q || c.connection.patient_name.toLowerCase().includes(q) || c.connection.patient.toLowerCase().includes(q))
      .sort((a, b) => b.openAlerts - a.openAlerts || a.connection.patient_name.localeCompare(b.connection.patient_name));
  });

  protected readonly totalAlerts = computed(() => this.cards().reduce((n, c) => n + c.openAlerts, 0));
  protected readonly totalNoResponse = computed(() => this.cards().reduce((n, c) => n + (c.summary?.not_confirmed ?? 0), 0));
  protected readonly takenPct = computed(() => {
    const due = this.cards().reduce((n, c) => n + (c.summary?.expected ?? 0), 0);
    const taken = this.cards().reduce((n, c) => n + (c.summary?.taken ?? 0), 0);
    return due > 0 ? (taken / due) * 100 : null;
  });

  protected readonly showConnect = signal(false);
  protected patientId = '';
  protected readonly requesting = signal(false);
  protected readonly requestError = signal('');

  ngOnInit(): void {
    this.load();
  }

  async load(): Promise<void> {
    this.loading.set(true);
    this.error.set('');
    try {
      const all = await this.api.connections();
      this.connections.set(all);
      const active = all.filter((c) => c.caregiver === this.auth.user()?.id && c.state === 'active');
      this.cards.set(await Promise.all(active.map((c) => this.loadCard(c))));
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }

  // Loads one patient's numbers. If one patient fails, the others still show.
  private async loadCard(connection: Connection): Promise<PatientCard> {
    const { start, end } = lastDays(7);
    try {
      const [profile, summary, alerts, readings] = await Promise.all([
        this.api.profile(connection.patient),
        this.api.summary(connection.patient, start, end),
        this.api.alerts(connection.id),
        this.api.readings(connection.patient),
      ]);
      const latest = (kind: Reading['kind']) =>
        readings.filter((r) => r.kind === kind).sort((a, b) => b.measured_at.localeCompare(a.measured_at))[0] ?? null;
      return {
        connection, condition: profile.condition, summary,
        openAlerts: alerts.filter((a) => !a.acknowledged).length,
        lastBp: latest('blood_pressure'), lastGlucose: latest('glucose'), failed: false,
      };
    } catch {
      return { connection, condition: null, summary: null, openAlerts: 0, lastBp: null, lastGlucose: null, failed: true };
    }
  }

  async request(): Promise<void> {
    this.requesting.set(true);
    this.requestError.set('');
    try {
      await this.api.requestConnection(this.patientId.trim());
      this.toast.show('Request sent. The patient must approve it in the app.');
      this.patientId = '';
      this.showConnect.set(false);
      await this.load();
    } catch (e) {
      this.requestError.set(errorMessage(e));
    } finally {
      this.requesting.set(false);
    }
  }

  initialsOf(name: string): string { return initials(name); }
  conditionText(c: string | null): string { return conditionLabel(c); }
  ago(iso: string): string { return timeAgo(iso); }
}
