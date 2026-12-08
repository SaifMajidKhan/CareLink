import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/api-error';
import { AdherenceSummary, Connection, Reading, User } from '../../core/models';
import { lastDays } from '../../core/dates';
import { Icon } from '../../shared/icon';
import { Skeleton } from '../../shared/skeleton';
import { ToastService } from '../../shared/toast';
import { conditionLabel, initials, timeAgo } from '../../shared/format';
import { SummaryPanel } from './panels/summary-panel';
import { DosesPanel } from './panels/doses-panel';
import { ReadingsPanel } from './panels/readings-panel';
import { SchedulesPanel } from './panels/schedules-panel';
import { AlertsPanel } from './panels/alerts-panel';
import { NotesPanel } from './panels/notes-panel';

type Tab = 'overview' | 'doses' | 'readings' | 'medicines' | 'alerts' | 'notes';

// One patient's page. The URL holds the connection ID; from it we find the patient ID.
@Component({
  selector: 'app-patient-detail',
  imports: [RouterLink, DecimalPipe, Icon, Skeleton, SummaryPanel, DosesPanel, ReadingsPanel, SchedulesPanel, AlertsPanel, NotesPanel],
  template: `
    <a class="back-link" routerLink="/patients"><app-icon name="back" [size]="16" />Dashboard</a>

    @if (error()) {
      <p class="banner banner-error" role="alert">{{ error() }}</p>
    } @else if (!connection()) {
      <div class="card"><app-skeleton [rows]="[40, 25, 100]" /></div>
    } @else {
      @let c = connection()!;
      <section class="patient-hero card">
        <div class="ph-top">
          <span class="avatar avatar-xl">{{ initialsOf(c.patient_name) }}</span>
          <div class="ph-name">
            <h1>{{ profile()?.name ?? c.patient_name }}</h1>
            <div class="ph-meta">
              <span class="chip">{{ conditionText() }}</span>
              <button class="chip chip-mono" type="button" title="Copy patient ID" (click)="copyId(c.patient)">{{ c.patient }}</button>
              <span class="chip chip-good"><app-icon name="shield" [size]="12" />Patient approved</span>
            </div>
          </div>
          <button class="btn btn-ghost btn-small" type="button" (click)="leave(c)">Stop caring</button>
        </div>

        <div class="ph-stats">
          <button type="button" class="ph-stat" (click)="tab.set('overview')">
            <span class="ph-label">Taken this week</span>
            <strong>{{ week() && week()!.expected > 0 ? (week()!.taken / week()!.expected * 100 | number: '1.0-0') + '%' : '-' }}</strong>
            <span class="muted tiny">{{ week() ? week()!.taken + ' of ' + week()!.expected + ' doses' : '' }}</span>
          </button>
          <button type="button" class="ph-stat" [class.ph-alert]="openAlerts() > 0" (click)="tab.set('alerts')">
            <span class="ph-label">Alerts to review</span>
            <strong>{{ openAlerts() }}</strong>
            <span class="muted tiny">{{ openAlerts() > 0 ? 'Needs your review' : 'All reviewed' }}</span>
          </button>
          <button type="button" class="ph-stat" (click)="tab.set('readings')">
            <span class="ph-label">Last blood pressure</span>
            <strong>{{ lastBp() ? lastBp()!.value + '/' + lastBp()!.secondary : '-' }}</strong>
            <span class="muted tiny">{{ lastBp() ? 'mmHg, ' + ago(lastBp()!.measured_at) : 'No readings' }}</span>
          </button>
          <button type="button" class="ph-stat" (click)="tab.set('readings')">
            <span class="ph-label">Last glucose</span>
            <strong>{{ lastGlucose() ? lastGlucose()!.value : '-' }}</strong>
            <span class="muted tiny">{{ lastGlucose() ? lastGlucose()!.unit + ', ' + ago(lastGlucose()!.measured_at) : 'No readings' }}</span>
          </button>
        </div>
      </section>

      <nav class="tabs" role="tablist">
        @for (t of tabs; track t.id) {
          <button type="button" role="tab" [class.active]="tab() === t.id" [attr.aria-selected]="tab() === t.id" (click)="tab.set(t.id)">
            <app-icon [name]="t.icon" [size]="16" />{{ t.label }}
            @if (t.id === 'alerts' && openAlerts() > 0) { <span class="count">{{ openAlerts() }}</span> }
          </button>
        }
      </nav>

      <div class="tab-body" [attr.data-tab]="tab()">
        @switch (tab()) {
          @case ('overview') { <app-summary-panel [patientId]="c.patient" /> }
          @case ('doses') { <app-doses-panel [patientId]="c.patient" /> }
          @case ('readings') { <app-readings-panel [patientId]="c.patient" /> }
          @case ('medicines') { <app-schedules-panel [patientId]="c.patient" /> }
          @case ('alerts') { <app-alerts-panel [connectionId]="c.id" (changed)="refreshAlerts()" /> }
          @case ('notes') { <app-notes-panel [connectionId]="c.id" /> }
        }
      </div>
    }
  `,
})
export class PatientDetailPage {
  private api = inject(ApiService);
  private router = inject(Router);
  private toast = inject(ToastService);

  // Filled from the route ":connectionId" (withComponentInputBinding).
  readonly connectionId = input.required<string>();

  protected readonly connection = signal<Connection | null>(null);
  protected readonly profile = signal<User | null>(null);
  protected readonly week = signal<AdherenceSummary | null>(null);
  protected readonly readings = signal<Reading[]>([]);
  protected readonly openAlerts = signal(0);
  protected readonly error = signal('');
  protected readonly tab = signal<Tab>('overview');

  protected readonly tabs: { id: Tab; label: string; icon: string }[] = [
    { id: 'overview', label: 'Overview', icon: 'chart' },
    { id: 'alerts', label: 'Alerts', icon: 'bell' },
    { id: 'doses', label: 'Dose history', icon: 'calendar' },
    { id: 'readings', label: 'BP and glucose', icon: 'heart' },
    { id: 'medicines', label: 'Medicines', icon: 'pill' },
    { id: 'notes', label: 'Notes', icon: 'note' },
  ];

  protected readonly conditionText = computed(() => conditionLabel(this.profile()?.condition));
  private latest(kind: Reading['kind']): Reading | null {
    return this.readings().filter((r) => r.kind === kind).sort((a, b) => b.measured_at.localeCompare(a.measured_at))[0] ?? null;
  }
  protected readonly lastBp = computed(() => this.latest('blood_pressure'));
  protected readonly lastGlucose = computed(() => this.latest('glucose'));

  constructor() {
    effect(() => {
      this.load(this.connectionId());
    });
  }

  private async load(id: string): Promise<void> {
    this.error.set('');
    this.connection.set(null);
    try {
      const found = (await this.api.connections()).find((c) => c.id === id);
      if (!found) { this.error.set('Patient connection not found.'); return; }
      if (found.state !== 'active') { this.error.set('This connection is not active, so the records are not available.'); return; }
      const { start, end } = lastDays(7);
      const [profile, week, readings, alerts] = await Promise.all([
        this.api.profile(found.patient),
        this.api.summary(found.patient, start, end),
        this.api.readings(found.patient),
        this.api.alerts(found.id),
      ]);
      this.profile.set(profile);
      this.week.set(week);
      this.readings.set(readings);
      this.openAlerts.set(alerts.filter((a) => !a.acknowledged).length);
      this.connection.set(found);
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }

  async refreshAlerts(): Promise<void> {
    const c = this.connection();
    if (!c) return;
    try {
      this.openAlerts.set((await this.api.alerts(c.id)).filter((a) => !a.acknowledged).length);
    } catch { /* the panel shows its own error */ }
  }

  async copyId(id: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(id);
      this.toast.show('Patient ID copied');
    } catch {
      this.toast.show('Could not copy. Select the ID and copy it by hand.', 'error');
    }
  }

  async leave(c: Connection): Promise<void> {
    if (!confirm(`Stop caring for ${c.patient_name}? You will lose access to their records.`)) return;
    try {
      await this.api.leaveConnection(c.id);
      this.toast.show(`You are no longer connected to ${c.patient_name}`);
      await this.router.navigateByUrl('/patients');
    } catch (e) {
      this.toast.show(errorMessage(e), 'error');
    }
  }

  initialsOf(name: string): string { return initials(name); }
  ago(iso: string): string { return timeAgo(iso); }
}
