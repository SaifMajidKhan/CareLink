import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { DecimalPipe, PercentPipe } from '@angular/common';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { AdherenceSummary } from '../../../core/models';
import { lastDays } from '../../../core/dates';

// Adherence overview for a chosen period. All numbers come from the API's /summary.
// The portal only displays them; it does not recalculate anything.
@Component({
  selector: 'app-summary-panel',
  imports: [PercentPipe, DecimalPipe, Skeleton],
  template: `
    <section class="card">
      <div class="panel-head">
        <h2>Adherence overview</h2>
        <div class="segmented">
          @for (d of ranges; track d) {
            <button type="button" [class.active]="days() === d" (click)="days.set(d)">{{ d }} days</button>
          }
        </div>
      </div>

      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      } @else if (!summary()) {
        <app-skeleton />
      } @else {
        @let s = summary()!;
        @if (s.expected === 0) {
          <p class="empty">No scheduled doses were due in this period.</p>
        } @else {
          <p class="plain-summary">
            In the last {{ days() }} days, <strong>{{ s.expected }}</strong> doses were due.
            The patient reported <strong class="t-good">{{ s.taken }} taken</strong> and <strong class="t-bad">{{ s.skipped }} skipped</strong>.
            <strong class="t-warn">{{ s.not_confirmed }}</strong> got no response.
          </p>
          <div class="stats">
            <div class="stat"><span class="stat-value">{{ s.expected }}</span><span class="stat-label">Doses due</span></div>
            <div class="stat good"><span class="stat-value">{{ s.taken }}</span><span class="stat-label">Reported taken</span></div>
            <div class="stat bad"><span class="stat-value">{{ s.skipped }}</span><span class="stat-label">Reported skipped</span></div>
            <div class="stat warn"><span class="stat-value">{{ s.not_confirmed }}</span><span class="stat-label">No response</span></div>
          </div>

          <div class="bar" aria-hidden="true">
            <span class="bar-good" [style.width.%]="pct().taken"></span>
            <span class="bar-bad" [style.width.%]="pct().skipped"></span>
            <span class="bar-warn" [style.width.%]="pct().none"></span>
          </div>

          <p>
            Reporting coverage:
            <strong>{{ s.reporting_coverage === null ? 'n/a' : (s.reporting_coverage | percent: '1.0-0') }}</strong>
            <span class="muted small">(doses with any report, taken or skipped)</span>
          </p>
          @if (takenShare() !== null) {
            <p>
              Taken among reported doses: <strong>{{ takenShare()! | number: '1.0-0' }}%</strong>
            </p>
          }
        }

        <div class="explain">
          <strong>How to read this</strong>
          <p>{{ s.definition }}</p>
          <p>Model status: <span class="badge">{{ s.ml.status }}</span> {{ s.ml.reason }}</p>
          <p>A care decision always belongs to the doctor or caregiver.</p>
        </div>
      }
    </section>
  `,
})
export class SummaryPanel {
  private api = inject(ApiService);
  readonly patientId = input.required<string>();

  protected readonly ranges = [7, 30, 90];
  protected readonly days = signal(7);
  protected readonly summary = signal<AdherenceSummary | null>(null);
  protected readonly error = signal('');

  // Bar widths only (display). Percent of doses due.
  protected readonly pct = computed(() => {
    const s = this.summary();
    if (!s || s.expected === 0) return { taken: 0, skipped: 0, none: 0 };
    return {
      taken: (s.taken / s.expected) * 100,
      skipped: (s.skipped / s.expected) * 100,
      none: (s.not_confirmed / s.expected) * 100,
    };
  });

  protected readonly takenShare = computed(() => {
    const s = this.summary();
    const reported = s ? s.taken + s.skipped : 0;
    return s && reported > 0 ? (s.taken / reported) * 100 : null;
  });

  constructor() {
    effect(() => {
      this.load(this.patientId(), this.days());
    });
  }

  private async load(patientId: string, days: number): Promise<void> {
    this.summary.set(null);
    this.error.set('');
    try {
      const { start, end } = lastDays(days);
      this.summary.set(await this.api.summary(patientId, start, end));
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }
}
