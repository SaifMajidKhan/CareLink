import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/api-error';
import { Account } from '../../core/models';

// Admin: link a coordinator to a patient. The patient still has to approve it in the app.
@Component({
  selector: 'app-assignments',
  imports: [FormsModule],
  template: `
    <header class="page-head">
      <div>
        <h1>Assign a coordinator</h1>
        <p class="muted">This sends a request. The patient must approve it before the coordinator sees any record.</p>
      </div>
    </header>

    @if (loadError()) {
      <p class="banner banner-error" role="alert">{{ loadError() }}</p>
    }

    <section class="card narrow">
      <form (ngSubmit)="assign()">
        <label class="field">
          <span>Patient</span>
          <select name="patient" [(ngModel)]="patientId" required>
            <option value="">Choose a patient</option>
            @for (p of patients(); track p.id) { <option [value]="p.id">{{ p.name }} ({{ p.id }})</option> }
          </select>
        </label>
        <label class="field">
          <span>Coordinator</span>
          <select name="coordinator" [(ngModel)]="coordinatorId" required>
            <option value="">Choose a coordinator</option>
            @for (c of coordinators(); track c.id) { <option [value]="c.id">{{ c.name }} ({{ c.id }})</option> }
          </select>
        </label>
        @if (coordinators().length === 0 && !loading()) {
          <p class="muted small">No enabled coordinator accounts exist yet.</p>
        }
        <button class="btn btn-primary" type="submit" [disabled]="saving() || !patientId || !coordinatorId">
          {{ saving() ? 'Sending...' : 'Send assignment request' }}
        </button>
      </form>
      @if (message()) { <p class="banner banner-success">{{ message() }}</p> }
      @if (error()) { <p class="banner banner-error" role="alert">{{ error() }}</p> }
    </section>
  `,
})
export class AssignmentsPage implements OnInit {
  private api = inject(ApiService);

  private readonly accounts = signal<Account[]>([]);
  protected readonly patients = computed(() => this.accounts().filter((a) => a.role === 'patient' && a.enabled));
  protected readonly coordinators = computed(() => this.accounts().filter((a) => a.role === 'coordinator' && a.enabled));
  protected readonly loading = signal(true);
  protected readonly loadError = signal('');
  protected readonly saving = signal(false);
  protected readonly message = signal('');
  protected readonly error = signal('');
  protected patientId = '';
  protected coordinatorId = '';

  async ngOnInit(): Promise<void> {
    try {
      this.accounts.set(await this.api.accounts());
    } catch (e) {
      this.loadError.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }

  async assign(): Promise<void> {
    this.saving.set(true);
    this.message.set('');
    this.error.set('');
    try {
      const res = await this.api.assignCoordinator(this.patientId, this.coordinatorId);
      this.message.set(res.message);
      this.patientId = '';
      this.coordinatorId = '';
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.saving.set(false);
    }
  }
}
