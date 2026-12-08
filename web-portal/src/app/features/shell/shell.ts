import { Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { Icon } from '../../shared/icon';
import { Toasts } from '../../shared/toast';
import { initials } from '../../shared/format';

interface NavItem { path: string; label: string; icon: string; }

// The frame around every signed-in page: side menu, user card, sign out, pop-up messages.
@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon, Toasts],
  template: `
    <div class="shell">
      <aside class="sidebar">
        <a class="brand" routerLink="/"><span class="brand-mark"><app-icon name="heart" [size]="16" /></span> CareLink</a>

        <p class="nav-label">{{ isAdmin() ? 'Administration' : 'Care' }}</p>
        <nav>
          @for (item of nav(); track item.path) {
            <a [routerLink]="item.path" routerLinkActive="active"><app-icon [name]="item.icon" />{{ item.label }}</a>
          }
        </nav>

        <p class="nav-label">Research</p>
        <nav>
          <a routerLink="/model-lab" routerLinkActive="active"><app-icon name="flask" />Model lab</a>
        </nav>

        <div class="sidebar-foot">
          <div class="user-card">
            <span class="avatar">{{ userInitials() }}</span>
            <div>
              <strong>{{ auth.user()?.name }}</strong>
              <span class="role-tag">{{ auth.role() }}</span>
            </div>
          </div>
          <button class="btn btn-ghost btn-block" type="button" (click)="auth.logout()"><app-icon name="logout" [size]="16" />Sign out</button>
        </div>
      </aside>

      <main class="content">
        <div class="demo-strip"><app-icon name="info" [size]="14" />FYP demonstration with fictional data. CareLink supports decisions, it never makes care decisions.</div>
        <div class="page-enter"><router-outlet /></div>
      </main>
    </div>
    <app-toasts />
  `,
})
export class Shell {
  protected readonly auth = inject(AuthService);
  protected readonly isAdmin = computed(() => this.auth.role() === 'admin');
  protected readonly userInitials = computed(() => initials(this.auth.user()?.name ?? '?'));

  protected readonly nav = computed<NavItem[]>(() =>
    this.isAdmin()
      ? [
          { path: '/admin/accounts', label: 'Accounts', icon: 'users' },
          { path: '/admin/assignments', label: 'Assign coordinator', icon: 'link' },
          { path: '/admin/activity', label: 'Activity log', icon: 'list' },
        ]
      : [{ path: '/patients', label: 'Dashboard', icon: 'home' }],
  );
}
