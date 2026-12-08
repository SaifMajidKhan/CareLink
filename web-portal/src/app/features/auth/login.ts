import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AuthService, PortalRoleError } from '../../core/auth.service';
import { errorMessage } from '../../core/api-error';
import { AuthLayout } from './auth-layout';

@Component({
  selector: 'app-login',
  imports: [ReactiveFormsModule, RouterLink, AuthLayout],
  template: `
    <app-auth-layout>
        <h2 class="auth-title">Welcome back</h2>
        <p class="muted">For caregivers, coordinators and admins. Patients use the Android app.</p>

        @if (expired) {
          <p class="banner banner-info">Your session ended. Please sign in again.</p>
        }
        @if (error()) {
          <p class="banner banner-error" role="alert">{{ error() }}</p>
        }

        <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
          <label class="field">
            <span>Email</span>
            <input type="email" formControlName="email" autocomplete="username" />
          </label>
          <label class="field">
            <span>Password</span>
            <input type="password" formControlName="password" autocomplete="current-password" />
          </label>
          <button class="btn btn-primary btn-block" type="submit" [disabled]="busy()">
            {{ busy() ? 'Signing in...' : 'Sign in' }}
          </button>
        </form>

        <p class="muted small">New caregiver? <a routerLink="/register">Create an account</a></p>
        <p class="muted tiny">FYP demonstration. Use fictional data only.</p>
    </app-auth-layout>
  `,
})
export class LoginPage {
  private auth = inject(AuthService);
  private router = inject(Router);

  protected readonly expired = !!inject(ActivatedRoute).snapshot.queryParamMap.get('expired');
  protected readonly busy = signal(false);
  protected readonly error = signal('');

  protected readonly form = inject(FormBuilder).nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(10)]],
  });

  async submit(): Promise<void> {
    if (this.form.invalid) {
      this.error.set('Enter a valid email and a password of at least 10 characters.');
      return;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const { email, password } = this.form.getRawValue();
      await this.auth.login(email, password);
      await this.router.navigateByUrl('/');
    } catch (e) {
      this.error.set(e instanceof PortalRoleError ? e.message : errorMessage(e));
    } finally {
      this.busy.set(false);
    }
  }
}
