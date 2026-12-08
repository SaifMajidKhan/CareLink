import { HttpErrorResponse } from '@angular/common/http';

// Turns any API failure into one clear sentence for the screen.
// FastAPI sends errors as { detail: "text" } or { detail: [{ msg: "text" }, ...] }.
export function errorMessage(error: unknown): string {
  if (error instanceof HttpErrorResponse) {
    if (error.status === 0) {
      return 'Cannot reach the CareLink server. Check your internet, or wait a minute if the server is waking up.';
    }
    const detail = error.error?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((d: { msg?: string }) => (d.msg ?? '').replace(/^Value error, /, ''))
        .filter(Boolean)
        .join('. ');
    }
    if (error.status === 429) return 'Too many attempts. Please wait a moment and try again.';
    return `Request failed (${error.status}).`;
  }
  return 'Something went wrong. Please try again.';
}
