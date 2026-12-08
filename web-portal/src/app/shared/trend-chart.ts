import { Component, computed, input } from '@angular/core';
import { DatePipe } from '@angular/common';

export interface ChartPoint { at: string; value: number; }
export interface ChartSeries { name: string; className: string; points: ChartPoint[]; }

const W = 640;
const H = 220;
const PAD = { left: 44, right: 12, top: 12, bottom: 28 };

// A small line chart drawn with plain SVG (no chart library to learn or defend).
// Points are spaced by their real time, so gaps between readings show as gaps.
@Component({
  selector: 'app-trend-chart',
  imports: [DatePipe],
  template: `
    <figure class="chart">
      <svg [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="ariaLabel()">
        @for (t of yTicks(); track t.value) {
          <line class="grid" [attr.x1]="PAD.left" [attr.x2]="W - PAD.right" [attr.y1]="t.y" [attr.y2]="t.y" />
          <text class="axis" [attr.x]="PAD.left - 6" [attr.y]="t.y + 4" text-anchor="end">{{ t.value }}</text>
        }
        <text class="axis" [attr.x]="PAD.left" [attr.y]="H - 8">{{ range().first | date: 'd MMM' }}</text>
        <text class="axis" [attr.x]="W - PAD.right" [attr.y]="H - 8" text-anchor="end">{{ range().last | date: 'd MMM' }}</text>

        @for (s of drawn(); track s.name) {
          <polyline [class]="'line ' + s.className" [attr.points]="s.path" />
          @for (p of s.dots; track $index) {
            <circle [class]="'dot ' + s.className" [attr.cx]="p.x" [attr.cy]="p.y" r="3.5"><title>{{ p.label }}</title></circle>
          }
        }
      </svg>
      <figcaption class="legend">
        @for (s of series(); track s.name) {
          <span><i [class]="'swatch ' + s.className"></i>{{ s.name }}</span>
        }
        <span class="muted">{{ unit() }}</span>
      </figcaption>
    </figure>
  `,
})
export class TrendChart {
  readonly series = input.required<ChartSeries[]>();
  readonly unit = input('');

  protected readonly W = W;
  protected readonly H = H;
  protected readonly PAD = PAD;

  private readonly all = computed(() => this.series().flatMap((s) => s.points));

  protected readonly range = computed(() => {
    const times = this.all().map((p) => Date.parse(p.at));
    const first = Math.min(...times);
    const last = Math.max(...times);
    return { first, last: last === first ? first + 1 : last };
  });

  private readonly yRange = computed(() => {
    const values = this.all().map((p) => p.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const pad = Math.max((max - min) * 0.15, 5);
    // Round so the 4 gaps between grid lines are whole multiples of 10.
    const low = Math.floor((min - pad) / 10) * 10;
    const span = Math.ceil((max + pad - low) / 40) * 40;
    return { min: low, max: low + span };
  });

  protected readonly yTicks = computed(() => {
    const { min, max } = this.yRange();
    const step = (max - min) / 4;
    return [0, 1, 2, 3, 4].map((i) => {
      const value = Math.round(min + step * i);
      return { value, y: this.y(value) };
    });
  });

  protected readonly drawn = computed(() =>
    this.series().map((s) => {
      const dots = s.points.map((p) => ({
        x: this.x(Date.parse(p.at)),
        y: this.y(p.value),
        label: `${s.name}: ${p.value} on ${new Date(p.at).toLocaleString()}`,
      }));
      return { name: s.name, className: s.className, dots, path: dots.map((d) => `${d.x},${d.y}`).join(' ') };
    }),
  );

  protected readonly ariaLabel = computed(() =>
    `Line chart of ${this.series().map((s) => s.name).join(' and ')} over time, ${this.all().length} points`,
  );

  private x(t: number): number {
    const { first, last } = this.range();
    return PAD.left + ((t - first) / (last - first)) * (W - PAD.left - PAD.right);
  }

  private y(v: number): number {
    const { min, max } = this.yRange();
    return H - PAD.bottom - ((v - min) / (max - min)) * (H - PAD.top - PAD.bottom);
  }
}
