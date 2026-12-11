import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from './api.service';
import { APP_CONFIG } from './config';
import { PortalRole, User } from './models';

const TOKEN_KEY = 'carelink.token';
const USER_KEY = 'carelink.user';

// Keeps who is signed in. Uses sessionStorage so the token is gone when the tab closes
// (health data is sensitive, so we do not keep people signed in for days on shared PCs).
@Injectable({ providedIn: 'root' })
export class AuthService {
  private api = inject(ApiService);
  private router = inject(Router);

  private readonly _user = signal<User | null>(this.readUser());
  readonly user = this._user.asReadonly();
  readonly isSignedIn = computed(() => this._user() !== null && this.token() !== null);
  readonly role = computed(() => this._user()?.role ?? null);

  token(): string | null {
    return sessionStorage.getItem(TOKEN_KEY);
  }

  async login(email: string, password: string): Promise<void> {
    const result = await this.api.login(email, password);
    await this.acceptSession(result.token, result.user);
  }

  async register(name: string, email: string, password: string): Promise<void> {
    const result = await this.api.register(name, email, password);
    await this.acceptSession(result.token, result.user);
  }

  async logout(): Promise<void> {
    try {
      if (this.token()) await this.api.logout();
    } catch {
      // Server may already consider the token expired. We clear locally either way.
    }
    this.clear();
    await this.router.navigateByUrl('/login');
  }

  // Called when the server says the token is no longer valid.
  expire(): void {
    this.clear();
    this.router.navigate(['/login'], { queryParams: { expired: 1 } });
  }

  hasRole(...roles: PortalRole[]): boolean {
    const r = this.role();
    return r !== null && (roles as string[]).includes(r);
  }

  private async acceptSession(token: string, user: User): Promise<void> {
    if (!(APP_CONFIG.portalRoles as readonly string[]).includes(user.role)) {
      // Close the session the server just opened, so no unused token is left behind.
      await this.api.logoutToken(token).catch(() => undefined);
      throw new PortalRoleError();
    }
    sessionStorage.setItem(TOKEN_KEY, token);
    sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    this._user.set(user);
  }

  private clear(): void {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
    this._user.set(null);
  }

  private readUser(): User | null {
    try {
      const raw = sessionStorage.getItem(USER_KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  }
}

export class PortalRoleError extends Error {
  constructor() {
    super('Patient accounts use the CareLink Android app. The web portal is for caregivers, coordinators and admins.');
  }
}
