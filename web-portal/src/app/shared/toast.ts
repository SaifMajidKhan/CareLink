import { Component, Injectable, inject, signal } from '@angular/core';
import { Icon } from './icon';

export interface Toast { id: number; text: string; kind: 'success' | 'error'; }

// Short pop-up messages ("Note saved") that disappear after a few seconds.
@Injectable({ providedIn: 'root' })
export class ToastService {
  readonly toasts = signal<Toast[]>([]);
  private next = 1;

  show(text: string, kind: Toast['kind'] = 'success'): void {
    const id = this.next++;
    this.toasts.update((t) => [...t, { id, text, kind }]);
    setTimeout(() => this.dismiss(id), 3500);
  }

  dismiss(id: number): void {
    this.toasts.update((t) => t.filter((x) => x.id !== id));
  }
}

@Component({
  selector: 'app-toasts',
  imports: [Icon],
  template: `
    <div class="toasts" aria-live="polite">
      @for (t of toast.toasts(); track t.id) {
        <div class="toast" [class.toast-error]="t.kind === 'error'">
          <app-icon [name]="t.kind === 'error' ? 'alert' : 'check'" [size]="16" />
          <span>{{ t.text }}</span>
          <button type="button" aria-label="Close" (click)="toast.dismiss(t.id)"><app-icon name="x" [size]="14" /></button>
        </div>
      }
    </div>
  `,
})
export class Toasts {
  protected readonly toast = inject(ToastService);
}
