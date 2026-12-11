import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../core/api-error';
import { Account, Role } from '../../core/models';
import { initials } from '../../shared/format';
import { ToastService } from '../../shared/toast';

// Admin: see all accounts and turn them on or off.
// Admins see account details only, never patients' health records (API rule).
@Component({
  selector: 'app-accounts',
  imports: [FormsModule],
  template: `
    <header class="page-head">
      <div>
        <h1>Accounts</h1>
        <p class="muted">Turn accounts on or off. Admins cannot see health records.</p>
      </div>
      <button class="btn" type="button" (click)="load()" [disabled]="loading()">Refresh</button>
    </header>

    <div class="stats">
      @for (r of roles; track r) {
        <div class="stat"><span class="stat-value">{{ count(r) }}</span><span class="stat-label">{{ r }}s</span></div>
      }
    </div>

    <section class="card">
      <div class="filters">
        <input type="search" name="q" [(ngModel)]="query" placeholder="Search name or ID" />
        <select name="role" [(ngModel)]="roleFilter">
          <option value="">All roles</option>
          @for (r of roles; track r) { <option [value]="r">{{ r }}</option> }
        </select>
      </div>

      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      }
      @if (loading()) {
        <p class="muted">Loading accounts...</p>
      } @else {
        <table class="table">
          <thead><tr><th>Name</th><th>ID</th><th>Role</th><th>Status</th><th></th></tr></thead>
          <tbody>
            @for (a of shown(); track a.id) {
              <tr>
                <td><span class="name-cell"><span class="avatar">{{ initialsOf(a.name) }}</span><strong>{{ a.name }}</strong></span></td>
                <td class="mono">{{ a.id }}</td>
                <td><span class="role-tag">{{ a.role }}</span></td>
                <td><span class="badge" [class.badge-good]="a.enabled" [class.badge-bad]="!a.enabled">{{ a.enabled ? 'enabled' : 'disabled' }}</span></td>
                <td class="right">
                  @if (a.id !== myId()) {
                    <button class="btn btn-small" type="button" [disabled]="busyId() === a.id" (click)="toggle(a)">
                      {{ a.enabled ? 'Disable' : 'Enable' }}
                    </button>
                  } @else {
                    <span class="muted tiny">you</span>
                  }
                </td>
              </tr>
            } @empty {
              <tr><td colspan="5" class="empty">No accounts match.</td></tr>
            }
          </tbody>
        </table>
      }
    </section>
  `,
})
export class AccountsPage implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);

  protected readonly roles: Role[] = ['patient', 'caregiver', 'coordinator', 'admin'];
  protected readonly accounts = signal<Account[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal('');
  protected readonly busyId = signal('');
  protected readonly myId = computed(() => this.auth.user()?.id);

  // Plain fields bound with ngModel; read inside shown() via the signals below.
  private readonly _query = signal('');
  private readonly _role = signal('');
  get query() { return this._query(); }
  set query(v: string) { this._query.set(v); }
  get roleFilter() { return this._role(); }
  set roleFilter(v: string) { this._role.set(v); }

  protected readonly shown = computed(() => {
    const q = this._query().trim().toLowerCase();
    const role = this._role();
    return this.accounts().filter(
      (a) => (!role || a.role === role) && (!q || a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q)),
    );
  });

  ngOnInit(): void {
    this.load();
  }

  initialsOf(n: string): string { return initials(n); }
  private toast = inject(ToastService);

  count(role: Role): number {
    return this.accounts().filter((a) => a.role === role).length;
  }

  async load(): Promise<void> {
    this.loading.set(true);
    this.error.set('');
    try {
      this.accounts.set(await this.api.accounts());
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }

  async toggle(a: Account): Promise<void> {
    const verb = a.enabled ? 'Disable' : 'Enable';
    if (!confirm(`${verb} ${a.name}'s account?`)) return;
    this.busyId.set(a.id);
    this.error.set('');
    try {
      const res = await this.api.setAccountEnabled(a.id, !a.enabled);
      this.accounts.update((list) => list.map((x) => (x.id === a.id ? { ...x, enabled: res.enabled } : x)));
      this.toast.show(`${a.name} is now ${res.enabled ? 'enabled' : 'disabled'}`);
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.busyId.set('');
    }
  }
}
