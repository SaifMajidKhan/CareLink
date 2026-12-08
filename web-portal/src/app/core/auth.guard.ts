import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { PortalRole } from './models';

// Blocks pages for people who are not signed in.
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  return auth.isSignedIn() ? true : inject(Router).createUrlTree(['/login']);
};

// Blocks pages for the wrong role (for example, a caregiver opening admin pages).
// The server checks roles too. This guard only keeps the UI tidy.
export function roleGuard(...roles: PortalRole[]): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    return auth.hasRole(...roles) ? true : inject(Router).createUrlTree(['/']);
  };
}

// Sends signed-in users away from the login page.
export const guestGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  return auth.isSignedIn() ? inject(Router).createUrlTree(['/']) : true;
};

// Picks the right home page for each role.
export const homeRedirect: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.isSignedIn()) return router.createUrlTree(['/login']);
  return router.createUrlTree([auth.role() === 'admin' ? '/admin/accounts' : '/patients']);
};
