import { Routes } from '@angular/router';
import { authGuard, guestGuard, homeRedirect, roleGuard } from './core/auth.guard';

// Pages load only when opened (lazy loading) so the first download stays small.
export const routes: Routes = [
  {
    path: 'login',
    canActivate: [guestGuard],
    loadComponent: () => import('./features/auth/login').then((m) => m.LoginPage),
  },
  {
    path: 'register',
    canActivate: [guestGuard],
    loadComponent: () => import('./features/auth/register').then((m) => m.RegisterPage),
  },
  {
    path: '',
    canActivate: [authGuard],
    loadComponent: () => import('./features/shell/shell').then((m) => m.Shell),
    children: [
      { path: '', pathMatch: 'full', canActivate: [homeRedirect], children: [] },
      {
        path: 'patients',
        canActivate: [roleGuard('caregiver', 'coordinator')],
        loadComponent: () => import('./features/patients/patient-list').then((m) => m.PatientListPage),
      },
      {
        path: 'patients/:connectionId',
        canActivate: [roleGuard('caregiver', 'coordinator')],
        loadComponent: () => import('./features/patients/patient-detail').then((m) => m.PatientDetailPage),
      },
      {
        path: 'admin/accounts',
        canActivate: [roleGuard('admin')],
        loadComponent: () => import('./features/admin/accounts').then((m) => m.AccountsPage),
      },
      {
        path: 'admin/assignments',
        canActivate: [roleGuard('admin')],
        loadComponent: () => import('./features/admin/assignments').then((m) => m.AssignmentsPage),
      },
      {
        path: 'admin/activity',
        canActivate: [roleGuard('admin')],
        loadComponent: () => import('./features/admin/activity').then((m) => m.ActivityPage),
      },
      {
        path: 'model-lab',
        loadComponent: () => import('./features/research/model-lab').then((m) => m.ModelLabPage),
      },
    ],
  },
  { path: '**', redirectTo: '' },
];
