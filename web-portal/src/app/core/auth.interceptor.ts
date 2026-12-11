import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { AuthService } from './auth.service';
import { APP_CONFIG } from './config';

// Adds "Authorization: Bearer <token>" to every request sent to our API.
// If the API answers 401 (token expired), we sign the user out.
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const token = auth.token();
  const isOurApi = req.url.startsWith(APP_CONFIG.apiBaseUrl);
  const isLogin = req.url.endsWith('/auth/login') || req.url.endsWith('/auth/register');

  const request = token && isOurApi ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;

  return next(request).pipe(
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && error.status === 401 && isOurApi && !isLogin && token) {
        auth.expire();
      }
      return throwError(() => error);
    }),
  );
};
