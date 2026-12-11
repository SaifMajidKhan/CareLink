import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { Schedule } from '../../../core/models';
import { isoDay } from '../../../core/dates';

// The patient's medicine schedules. Read-only: only the patient can change them (API rule).
@Component({
  selector: 'app-schedules-panel',
  imports: [DatePipe, Skeleton],
  template: `
    <section class="card">
      <h2>Medicines</h2>
      <p class="muted small">Only the patient can add or stop a medicine, from the app.</p>
      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      } @else if (schedules() === null) {
        <app-skeleton />
      } @else if (schedules()!.length === 0) {
        <p class="empty">No medicines scheduled.</p>
      } @else {
        <table class="table">
          <thead><tr><th>Medicine</th><th>Times</th><th>From</th><th>Until</th><th>Status</th></tr></thead>
          <tbody>
            @for (s of ordered(); track s.id) {
              <tr>
                <td><strong>{{ s.name }}</strong><br /><span class="muted small">{{ s.instructions }}</span></td>
                <td>{{ s.times.join(', ') }} <span class="muted tiny">({{ s.timezone }})</span></td>
                <td>{{ s.start | date: 'd MMM y' }}</td>
                <td>{{ s.end ? (s.end | date: 'd MMM y') : 'Ongoing' }}</td>
                <td><span class="badge" [class.badge-good]="isCurrent(s)">{{ isCurrent(s) ? 'current' : 'ended' }}</span></td>
              </tr>
            }
          </tbody>
        </table>
      }
    </section>
  `,
})
export class SchedulesPanel {
  private api = inject(ApiService);
  readonly patientId = input.required<string>();

  protected readonly schedules = signal<Schedule[] | null>(null);
  protected readonly error = signal('');
  private readonly today = isoDay(new Date());

  protected readonly ordered = computed(() =>
    [...(this.schedules() ?? [])].sort((a, b) => Number(this.isCurrent(b)) - Number(this.isCurrent(a)) || b.start.localeCompare(a.start)),
  );

  constructor() {
    effect(() => {
      this.load(this.patientId());
    });
  }

  isCurrent(s: Schedule): boolean {
    return !s.end || s.end >= this.today;
  }

  private async load(patientId: string): Promise<void> {
    this.schedules.set(null);
    this.error.set('');
    try {
      this.schedules.set(await this.api.schedules(patientId));
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }
}
