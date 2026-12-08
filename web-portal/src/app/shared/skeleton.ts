import { Component, input } from '@angular/core';

// Grey shimmering blocks shown while data loads, so the page does not jump.
@Component({
  selector: 'app-skeleton',
  template: `
    @for (r of rows(); track $index) {
      <div class="skeleton" [style.width.%]="r"></div>
    }
  `,
  host: { class: 'skeleton-group', 'aria-busy': 'true', 'aria-label': 'Loading' },
})
export class Skeleton {
  readonly rows = input<number[]>([100, 85, 92, 70]);
}
