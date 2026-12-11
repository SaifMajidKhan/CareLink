import { TestBed } from '@angular/core/testing';
import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { AuthService, PortalRoleError } from './auth.service';
import { authInterceptor } from './auth.interceptor';
import { APP_CONFIG } from './config';

describe('AuthService and authInterceptor', () => {
  let auth: AuthService;
  let http: HttpTestingController;
  const base = APP_CONFIG.apiBaseUrl;

  beforeEach(() => {
    sessionStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    auth = TestBed.inject(AuthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('signs in a caregiver and stores the session', async () => {
    const done = auth.login('care@example.com', 'password1234');
    http.expectOne(`${base}/auth/login`).flush({
      token: 'tok-1',
      user: { id: 'CL-1', name: 'Ali', role: 'caregiver', condition: '' },
    });
    await done;
    expect(auth.isSignedIn()).toBe(true);
    expect(auth.role()).toBe('caregiver');
  });

  it('refuses patient accounts on the portal', async () => {
    const done = auth.login('pat@example.com', 'password1234');
    http.expectOne(`${base}/auth/login`).flush({
      token: 'tok-2',
      user: { id: 'CL-2', name: 'Sara', role: 'patient', condition: 'diabetes' },
    });
    await Promise.resolve();
    const out = http.expectOne(`${base}/auth/logout`);
    expect(out.request.headers.get('Authorization')).toBe('Bearer tok-2');
    out.flush({ signed_out: true });
    await expect(done).rejects.toBeInstanceOf(PortalRoleError);
    expect(auth.isSignedIn()).toBe(false);
  });

  it('adds the bearer token to API requests', async () => {
    sessionStorage.setItem('carelink.token', 'tok-3');
    const client = TestBed.inject(HttpClient);
    const req = firstValueFrom(client.get(`${base}/me`));
    const call = http.expectOne(`${base}/me`);
    expect(call.request.headers.get('Authorization')).toBe('Bearer tok-3');
    call.flush({});
    await req;
  });

  it('does not send the token to other websites', async () => {
    sessionStorage.setItem('carelink.token', 'tok-4');
    const client = TestBed.inject(HttpClient);
    const req = firstValueFrom(client.get('https://example.com/x'));
    const call = http.expectOne('https://example.com/x');
    expect(call.request.headers.has('Authorization')).toBe(false);
    call.flush({});
    await req;
  });
});
