import { HttpErrorResponse } from '@angular/common/http';
import { errorMessage } from './api-error';

describe('errorMessage', () => {
  it('uses the FastAPI detail text', () => {
    const e = new HttpErrorResponse({ status: 401, error: { detail: 'Email or password is incorrect' } });
    expect(errorMessage(e)).toBe('Email or password is incorrect');
  });

  it('joins validation messages and removes the "Value error" prefix', () => {
    const e = new HttpErrorResponse({
      status: 422,
      error: { detail: [{ msg: 'Value error, Enter a valid email address' }, { msg: 'Field required' }] },
    });
    expect(errorMessage(e)).toBe('Enter a valid email address. Field required');
  });

  it('explains a network failure', () => {
    const e = new HttpErrorResponse({ status: 0 });
    expect(errorMessage(e)).toContain('Cannot reach the CareLink server');
  });

  it('handles unknown errors', () => {
    expect(errorMessage(new Error('x'))).toBe('Something went wrong. Please try again.');
  });
});
