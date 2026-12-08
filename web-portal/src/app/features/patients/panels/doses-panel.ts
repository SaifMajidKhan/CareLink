import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { Dose, DoseStatus } from '../../../core/models';
import { lastDays } from '../../../core/dates';

// Every scheduled dose in the period with what the patient reported.
@Component({
  selector: 'app-doses-panel',
  imports: [DatePipe, Skeleton],
  template: `
    <section class="card">
      <div class="panel-head">
        <h2>Dose history</h2>
        <div class="segmented">
          @for (d of ranges; track d) {
            <button type="button" [class.active]="days() === d" (click)="days.set(d)">{{ d }} days</button>
          }
        </div>
      </div>
      <div class="filters">
        @for (f of filters; track f.id) {
          <label class="check"><input type="radio" name="doseFilter" [checked]="filter() === f.id" (change)="filter.set(f.id)" /> {{ f.label }}</label>
        }
      </div>

      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      } @else if (doses() === null) {
        <app-skeleton />
      } @else if (shown().length === 0) {
        <p class="empty">No doses match.</p>
      } @else {
        <table class="table">
          <thead><tr><th>Due</th><th>Medicine</th><th>Status</th><th>Details</th></tr></thead>
          <tbody>
            @for (d of shown(); track d.key) {
              <tr>
                <td>{{ d.scheduled_at | date: 'EEE d MMM, HH:mm' }}</td>
                <td><strong>{{ d.name }}</strong><br /><span class="muted small">{{ d.instructions }}</span></td>
                <td><span class="badge" [class]="badgeClass(d.status)">{{ label(d.status) }}</span></td>
                <td class="small">
                  @if (d.report?.taken_at) {
                    Taken {{ d.report!.taken_at | date: 'd MMM, HH:mm' }}@if (d.report!.approximate) { (approx.)}
                  }
                  @if (d.report?.reason) { <div class="muted">Reason: {{ d.report!.reason }}</div> }
                  @if (d.report && d.report.version > 1) { <div class="muted">Corrected (v{{ d.report.version }})</div> }
                </td>
              </tr>
            }
          </tbody>
        </table>
      }
    </section>
  `,
})
export class DosesPanel {
  private api = inject(ApiService);
  readonly patientId = input.required<string>();

  protected readonly ranges = [7, 30, 90];
  protected readonly filters: { id: DoseStatus | 'all'; label: string }[] = [
    { id: 'all', label: 'All' },
    { id: 'taken', label: 'Taken' },
    { id: 'skipped', label: 'Skipped' },
    { id: 'not_confirmed', label: 'No response' },
    { id: 'upcoming', label: 'Upcoming' },
  ];
  protected readonly days = signal(7);
  protected readonly filter = signal<DoseStatus | 'all'>('all');
  protected readonly doses = signal<Dose[] | null>(null);
  protected readonly error = signal('');

  // Newest first for reading.
  protected readonly shown = computed(() => {
    const list = this.doses() ?? [];
    const f = this.filter();
    return list.filter((d) => f === 'all' || d.status === f).slice().reverse();
  });

  constructor() {
    effect(() => {
      this.load(this.patientId(), this.days());
    });
  }

  private async load(patientId: string, days: number): Promise<void> {
    this.doses.set(null);
    this.error.set('');
    try {
      const { start, end } = lastDays(days);
      this.doses.set(await this.api.doses(patientId, start, end));
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }

  label(s: DoseStatus): string {
    return { taken: 'Taken', skipped: 'Skipped', not_confirmed: 'No response', upcoming: 'Upcoming' }[s];
  }

  badgeClass(s: DoseStatus): string {
    return { taken: 'badge badge-good', skipped: 'badge badge-bad', not_confirmed: 'badge badge-warn', upcoming: 'badge' }[s];
  }
}
