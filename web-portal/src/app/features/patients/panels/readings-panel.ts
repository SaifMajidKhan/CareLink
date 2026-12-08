import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { Reading } from '../../../core/models';
import { TrendChart, ChartSeries } from '../../../shared/trend-chart';

// Blood pressure and glucose readings the patient entered in the app.
// Shown as recorded. The portal adds no thresholds or flags (that logic belongs to the API).
@Component({
  selector: 'app-readings-panel',
  imports: [DatePipe, TrendChart, Skeleton],
  template: `
    @if (error()) {
      <p class="banner banner-error" role="alert">{{ error() }}</p>
    } @else if (readings() === null) {
      <app-skeleton />
    } @else {
      <section class="card">
        <h2>Blood pressure (mmHg)</h2>
        @if (bp().length === 0) {
          <p class="empty">No blood pressure readings yet.</p>
        } @else {
          <app-trend-chart [series]="bpSeries()" unit="mmHg" />
        }
      </section>

      <section class="card">
        <h2>Glucose</h2>
        @if (glucose().length === 0) {
          <p class="empty">No glucose readings yet.</p>
        } @else {
          @if (glucoseUnits().length > 1) {
            <p class="muted small">Readings use more than one unit, so the chart shows only {{ glucoseUnits()[0] }}. All readings are in the table.</p>
          }
          <app-trend-chart [series]="glucoseSeries()" [unit]="glucoseUnits()[0]" />
        }
      </section>

      <section class="card">
        <h2>All readings</h2>
        @if (readings()!.length === 0) {
          <p class="empty">The patient has not entered any readings.</p>
        } @else {
          <table class="table">
            <thead><tr><th>Measured</th><th>Type</th><th>Value</th></tr></thead>
            <tbody>
              @for (r of readings(); track r.id) {
                <tr>
                  <td>{{ r.measured_at | date: 'EEE d MMM y, HH:mm' }}</td>
                  <td>{{ r.kind === 'blood_pressure' ? 'Blood pressure' : 'Glucose' }}</td>
                  <td><strong>{{ r.kind === 'blood_pressure' ? r.value + '/' + r.secondary : r.value }}</strong> {{ r.unit }}</td>
                </tr>
              }
            </tbody>
          </table>
        }
      </section>
    }
  `,
})
export class ReadingsPanel {
  private api = inject(ApiService);
  readonly patientId = input.required<string>();

  protected readonly readings = signal<Reading[] | null>(null);
  protected readonly error = signal('');

  // Oldest first for charts.
  private readonly sorted = computed(() =>
    [...(this.readings() ?? [])].sort((a, b) => a.measured_at.localeCompare(b.measured_at)),
  );
  protected readonly bp = computed(() => this.sorted().filter((r) => r.kind === 'blood_pressure'));
  protected readonly glucose = computed(() => this.sorted().filter((r) => r.kind === 'glucose'));
  protected readonly glucoseUnits = computed(() => [...new Set(this.glucose().map((r) => r.unit))]);

  protected readonly bpSeries = computed<ChartSeries[]>(() => [
    { name: 'Systolic', className: 'line-a', points: this.bp().map((r) => ({ at: r.measured_at, value: r.value })) },
    { name: 'Diastolic', className: 'line-b', points: this.bp().map((r) => ({ at: r.measured_at, value: r.secondary ?? 0 })) },
  ]);

  protected readonly glucoseSeries = computed<ChartSeries[]>(() => {
    const unit = this.glucoseUnits()[0];
    return [{
      name: 'Glucose', className: 'line-a',
      points: this.glucose().filter((r) => r.unit === unit).map((r) => ({ at: r.measured_at, value: r.value })),
    }];
  });

  constructor() {
    effect(() => {
      this.load(this.patientId());
    });
  }

  private async load(patientId: string): Promise<void> {
    this.readings.set(null);
    this.error.set('');
    try {
      this.readings.set(await this.api.readings(patientId));
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }
}
