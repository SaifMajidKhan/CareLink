import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../core/api-error';
import { AuthLayout } from './auth-layout';

// The API lets the public register only as patient or caregiver.
// The portal registers caregivers. Coordinators and admins are created by the team.
@Component({
  selector: 'app-register',
  imports: [ReactiveFormsModule, RouterLink, AuthLayout],
  template: `
    <app-auth-layout>
        <h2 class="auth-title">Create a caregiver account</h2>
        <p class="muted">After signing up, ask the patient for their CareLink ID and send a connection request. The patient must approve it in the app.</p>

        @if (error()) {
          <p class="banner banner-error" role="alert">{{ error() }}</p>
        }

        <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
          <label class="field">
            <span>Full name</span>
            <input type="text" formControlName="name" autocomplete="name" maxlength="80" />
          </label>
          <label class="field">
            <span>Email</span>
            <input type="email" formControlName="email" autocomplete="email" />
          </label>
          <label class="field">
            <span>Password (at least 10 characters)</span>
            <input type="password" formControlName="password" autocomplete="new-password" />
          </label>
          <button class="btn btn-primary btn-block" type="submit" [disabled]="busy()">
            {{ busy() ? 'Creating account...' : 'Create account' }}
          </button>
        </form>

        <p class="muted small">Already registered? <a routerLink="/login">Sign in</a></p>
    </app-auth-layout>
  `,
})
export class RegisterPage {
  private auth = inject(AuthService);
  private router = inject(Router);

  protected readonly busy = signal(false);
  protected readonly error = signal('');

  protected readonly form = inject(FormBuilder).nonNullable.group({
    name: ['', [Validators.required, Validators.maxLength(80)]],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(10), Validators.maxLength(128)]],
  });

  async submit(): Promise<void> {
    if (this.form.invalid) {
      this.error.set('Fill in your name, a valid email and a password of at least 10 characters.');
      return;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const { name, email, password } = this.form.getRawValue();
      await this.auth.register(name.trim(), email, password);
      await this.router.navigateByUrl('/');
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.busy.set(false);
    }
  }
}
