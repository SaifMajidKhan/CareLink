import { Component, signal } from '@angular/core';
import { Icon } from '../../shared/icon';

const KEY = 'carelink.guide.dismissed';

// First-visit guide: 3 short steps explaining how CareLink works. Can be closed for good.
@Component({
  selector: 'app-welcome-guide',
  imports: [Icon],
  template: `
    @if (open()) {
      <section class="guide card">
        <div class="guide-head">
          <div>
            <h2>How CareLink works</h2>
            <p class="muted small">Three steps. You can close this and it will not come back.</p>
          </div>
          <button class="icon-btn" type="button" aria-label="Close guide" (click)="close()"><app-icon name="x" /></button>
        </div>
        <ol class="guide-steps">
          <li>
            <span class="step-num">1</span>
            <div><strong>Connect</strong><p>Ask the patient for their CareLink ID and send a request. The patient approves it in their app.</p></div>
          </li>
          <li>
            <span class="step-num">2</span>
            <div><strong>Follow along</strong><p>The patient logs medicines, blood pressure and glucose. You see it here, updated live.</p></div>
          </li>
          <li>
            <span class="step-num">3</span>
            <div><strong>Review and decide</strong><p>Alerts tell you what happened and why. You decide what to do. The system never decides care.</p></div>
          </li>
        </ol>
      </section>
    }
  `,
})
export class WelcomeGuide {
  protected readonly open = signal(this.readOpen());

  close(): void {
    try { localStorage.setItem(KEY, '1'); } catch { /* storage blocked: just hide for now */ }
    this.open.set(false);
  }

  private readOpen(): boolean {
    try { return localStorage.getItem(KEY) !== '1'; } catch { return true; }
  }
}
