import { Component } from '@angular/core';
import { Icon } from '../../shared/icon';

// Two-column frame for login and sign-up: product story on the left, form on the right.
@Component({
  selector: 'app-auth-layout',
  imports: [Icon],
  template: `
    <div class="auth-split">
      <section class="auth-hero">
        <div class="brand brand-light"><span class="brand-mark"><app-icon name="heart" [size]="16" /></span> CareLink</div>
        <div class="hero-copy">
          <h1>Care between clinic visits.</h1>
          <p>Patients with hypertension or diabetes log medicines and readings in the CareLink app. Their care team follows along here.</p>
          <ul class="hero-points">
            <li><app-icon name="pill" /><span><strong>See adherence</strong> for every patient at a glance</span></li>
            <li><app-icon name="bell" /><span><strong>Every alert explains itself</strong>, with the reason it fired</span></li>
            <li><app-icon name="shield" /><span><strong>Patient approved.</strong> Records open only after the patient says yes</span></li>
          </ul>
        </div>
        <p class="hero-foot">BSCS Final Year Project, Riphah International University. Fictional data only.</p>
      </section>
      <section class="auth-form-side">
        <div class="auth-card"><ng-content /></div>
      </section>
    </div>
  `,
})
export class AuthLayout {}
