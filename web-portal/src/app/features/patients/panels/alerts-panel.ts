import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { ToastService } from '../../../shared/toast';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { Alert } from '../../../core/models';

// Review items from the API. Each one says why it exists (the patient reported a skipped dose).
// Acknowledging means "I have seen it". It does not change care.
@Component({
  selector: 'app-alerts-panel',
  imports: [DatePipe, Skeleton],
  template: `
    <section class="card">
      <div class="panel-head">
        <h2>Alerts to review</h2>
        <label class="check"><input type="checkbox" [checked]="showDone()" (change)="showDone.set(!showDone())" /> Show acknowledged</label>
      </div>
      <p class="muted small">Why an alert appears: the patient reported a dose as skipped. No alert is made from guesses or from the model.</p>

      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      }
      @if (alerts() === null) {
        <app-skeleton />
      } @else if (shown().length === 0) {
        <p class="empty">{{ open() === 0 ? 'Nothing to review.' : 'No alerts match.' }}</p>
      } @else {
        <ul class="alert-list">
          @for (a of shown(); track a.id) {
            <li [class.done]="a.acknowledged">
              <div>
                <strong>{{ a.day | date: 'EEE d MMM y' }}</strong>
                <p>{{ a.message }}</p>
              </div>
              @if (a.acknowledged) {
                <span class="badge badge-good">Acknowledged</span>
              } @else {
                <button class="btn btn-small btn-primary" type="button" [disabled]="busyId() === a.id" (click)="ack(a)">
                  {{ busyId() === a.id ? 'Saving...' : 'Acknowledge' }}
                </button>
              }
            </li>
          }
        </ul>
      }
    </section>
  `,
})
export class AlertsPanel {
  private api = inject(ApiService);
  readonly connectionId = input.required<string>();
  readonly changed = output<void>();
  private toast = inject(ToastService);

  protected readonly alerts = signal<Alert[] | null>(null);
  protected readonly error = signal('');
  protected readonly showDone = signal(false);
  protected readonly busyId = signal('');

  protected readonly open = computed(() => (this.alerts() ?? []).filter((a) => !a.acknowledged).length);
  protected readonly shown = computed(() =>
    (this.alerts() ?? [])
      .filter((a) => this.showDone() || !a.acknowledged)
      .sort((a, b) => b.day.localeCompare(a.day)),
  );

  constructor() {
    effect(() => {
      this.load(this.connectionId());
    });
  }

  private async load(connectionId: string): Promise<void> {
    this.error.set('');
    try {
      this.alerts.set(await this.api.alerts(connectionId));
    } catch (e) {
      this.alerts.set([]);
      this.error.set(errorMessage(e));
    }
  }

  async ack(a: Alert): Promise<void> {
    this.busyId.set(a.id);
    this.error.set('');
    try {
      await this.api.acknowledge(this.connectionId(), a.report_id);
      await this.load(this.connectionId());
      this.toast.show('Alert marked as reviewed');
      this.changed.emit();
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.busyId.set('');
    }
  }
}
