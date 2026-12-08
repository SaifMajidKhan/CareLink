import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/api-error';
import { Account, AuditEntry } from '../../core/models';

// Admin: the last 100 actions in the system (who did what, when). No health data is shown.
@Component({
  selector: 'app-activity',
  imports: [DatePipe],
  template: `
    <header class="page-head">
      <div>
        <h1>Activity log</h1>
        <p class="muted">Latest 100 actions. The server never sends health details here.</p>
      </div>
      <button class="btn" type="button" (click)="load()" [disabled]="loading()">Refresh</button>
    </header>

    <section class="card">
      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      }
      @if (loading()) {
        <p class="muted">Loading...</p>
      } @else {
        <table class="table">
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th></tr></thead>
          <tbody>
            @for (e of entries(); track e.id) {
              <tr>
                <td>{{ e.at | date: 'd MMM y, HH:mm:ss' }}</td>
                <td>{{ nameOf(e.actor) }}<br /><span class="mono tiny">{{ e.actor }}</span></td>
                <td><span class="badge">{{ e.action }}</span></td>
                <td class="mono tiny">{{ e.target }}</td>
              </tr>
            } @empty {
              <tr><td colspan="4" class="empty">No activity yet.</td></tr>
            }
          </tbody>
        </table>
      }
    </section>
  `,
})
export class ActivityPage implements OnInit {
  private api = inject(ApiService);

  protected readonly entries = signal<AuditEntry[]>([]);
  private readonly accounts = signal<Account[]>([]);
  private readonly names = computed(() => new Map(this.accounts().map((a) => [a.id, a.name])));
  protected readonly loading = signal(true);
  protected readonly error = signal('');

  ngOnInit(): void {
    this.load();
  }

  nameOf(id: string): string {
    return this.names().get(id) ?? 'Unknown account';
  }

  async load(): Promise<void> {
    this.loading.set(true);
    this.error.set('');
    try {
      const [entries, accounts] = await Promise.all([this.api.activity(), this.api.accounts()]);
      this.entries.set(entries);
      this.accounts.set(accounts);
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }
}
