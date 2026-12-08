import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { JsonPipe } from '@angular/common';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/api-error';
import { SyntheticExample } from '../../core/models';
import { Icon } from '../../shared/icon';
import { Skeleton } from '../../shared/skeleton';

type Metrics = Record<string, number>;

// Plain-language names for the model's inputs (keys sent by the API).
const INPUT_TEXT: Record<string, string> = {
  scheduled_doses_14d: 'doses were due',
  taken_reports_14d: 'were reported taken',
  skipped_reports_14d: 'were reported skipped',
  unconfirmed_doses_14d: 'had no response',
  taken_reports_3d: 'reported taken',
  skipped_reports_3d: 'reported skipped',
  unconfirmed_doses_3d: 'with no response',
};

// Explains the synthetic-data model to anyone, in plain words.
// Every number on this page comes from the API. The page only translates them.
@Component({
  selector: 'app-model-lab',
  imports: [JsonPipe, Icon, Skeleton],
  template: `
    <header class="page-head">
      <div>
        <h1>Model lab</h1>
        <p class="muted">What our practice AI model does, and how good it is, in plain words.</p>
      </div>
    </header>

    @if (error()) {
      <p class="banner banner-error" role="alert">{{ error() }}</p>
    } @else if (!ex()) {
      <div class="card"><app-skeleton /></div>
    } @else {
      @let e = ex()!;

      <section class="card lab-intro">
        <span class="lab-icon"><app-icon name="flask" [size]="22" /></span>
        <div>
          <h2>What is this?</h2>
          <p>A small AI model that tries to guess one thing: <strong>will this patient miss medicines soon?</strong></p>
          <p>It learned from <strong>made-up patients</strong> (synthetic data), not real people. So it is a practice model. It is <strong>not used for any real patient and never creates alerts.</strong></p>
        </div>
      </section>

      <h2 class="section-title">How it works</h2>
      <div class="steps-row">
        <div class="step card"><span class="step-num">1</span><strong>Look back</strong><p>It counts what happened with the patient's doses in the last 14 days and the last 3 days.</p></div>
        <app-icon class="step-arrow" name="arrow" />
        <div class="step card"><span class="step-num">2</span><strong>Give a score</strong><p>It turns those counts into a score from 0% to 100%. Higher means more likely to miss doses.</p></div>
        <app-icon class="step-arrow" name="arrow" />
        <div class="step card"><span class="step-num">3</span><strong>Compare with a line</strong><p>If the score reaches {{ pct(e.threshold) }}%, it says "may miss doses". Below it, "probably fine".</p></div>
      </div>

      <h2 class="section-title">Try it on an invented patient</h2>
      <div class="grid-2">
        <section class="card">
          <h3>What the model sees</h3>
          @if (story(); as s) {
            <p class="story">In the last <strong>14 days</strong>: {{ s.long }}.</p>
            <p class="story">In the last <strong>3 days</strong>: {{ s.short }}.</p>
          } @else {
            <ul>@for (k of keys(e.sample); track k) { <li>{{ k }}: {{ e.sample[k] }}</li> }</ul>
          }
          <p class="muted tiny">This patient is invented. Not a real person.</p>
        </section>

        <section class="card">
          <h3>What the model says</h3>
          <div class="gauge">
            <div class="gauge-track">
              <span class="gauge-fill" [class.gauge-high]="e.class_at_threshold === 1" [style.width.%]="e.score * 100"></span>
              <span class="gauge-line" [style.left.%]="e.threshold * 100"><span>line {{ pct(e.threshold) }}%</span></span>
            </div>
            <div class="gauge-scale"><span>0%</span><span>100%</span></div>
          </div>
          <p class="verdict">
            Score <strong>{{ pct(e.score) }}%</strong>.
            @if (e.class_at_threshold === 1) {
              That reaches the line, so the model says <span class="pill pill-bad">may miss doses</span>
            } @else {
              That is below the {{ pct(e.threshold) }}% line, so the model says <span class="pill pill-good">probably fine</span>
            }
          </p>
          <p class="muted small">Even if it said "may miss doses", a doctor or caregiver would decide what to do. The model never decides.</p>
        </section>
      </div>

      @if (quality(); as q) {
        <h2 class="section-title">How good is it?</h2>
        <p class="muted">We tested it on {{ testedOn() }} made-up cases it had not seen before. Out of every 100:</p>
        <div class="quality-grid">
          <div class="quality card">
            <span class="q-big">{{ q.recall }}</span>
            <strong>caught</strong>
            <p>Of 100 patients who really missed doses, the model warned about {{ q.recall }}. It missed the other {{ 100 - q.recall }}.</p>
          </div>
          <div class="quality card">
            <span class="q-big">{{ q.precision }}</span>
            <strong>right warnings</strong>
            <p>Of 100 warnings it gave, {{ q.precision }} were correct. {{ 100 - q.precision }} were false alarms.</p>
          </div>
          <div class="quality card">
            <span class="q-big">{{ q.accuracy }}</span>
            <strong>correct overall</strong>
            <p>
              Right about {{ q.accuracy }} of 100 patients.
              @if (q.baselineAccuracy !== null) { Just guessing "everyone is fine" gets {{ q.baselineAccuracy }} right. }
            </p>
          </div>
        </div>

        <section class="card verdict-card" [class.verdict-weak]="q.recall < 50">
          <app-icon [name]="q.recall < 50 ? 'alert' : 'check'" [size]="20" />
          <div>
            <strong>Honest verdict</strong>
            @if (q.recall < 50) {
              <p>It is better than guessing, but it misses most patients who will miss doses ({{ 100 - q.recall }} of 100). That is not good enough for real care, and that is why CareLink does not use it for real alerts.</p>
            } @else {
              <p>It catches most patients who will miss doses. It still learned from made-up data, so it must be tested on real data before any real use.</p>
            }
          </div>
        </section>
      }

      <button class="btn btn-ghost" type="button" (click)="tech.set(!tech())">
        {{ tech() ? 'Hide' : 'Show' }} technical details
      </button>

      @if (tech()) {
        <section class="card tech">
          <h3>Technical details</h3>
          @if (table(); as t) {
            <table class="table">
              <thead><tr><th>Metric</th>@for (m of t.models; track m) { <th class="right">{{ nice(m) }}</th> }</tr></thead>
              <tbody>
                @for (row of t.rows; track row.metric) {
                  <tr><td>{{ nice(row.metric) }}</td>@for (v of row.values; track $index) { <td class="right mono">{{ v }}</td> }</tr>
                }
              </tbody>
            </table>
          } @else {
            <pre class="code">{{ e.validation | json }}</pre>
          }
          <dl class="glossary">
            <dt>Recall</dt><dd>Share of real "missed doses" cases the model caught.</dd>
            <dt>Precision</dt><dd>Share of the model's warnings that were correct.</dd>
            <dt>ROC AUC</dt><dd>How well it ranks risky above safe patients. 0.5 is a coin flip, 1.0 is perfect.</dd>
            <dt>Brier score</dt><dd>How far its scores are from the truth. Lower is better.</dd>
            <dt>Majority baseline</dt><dd>A "model" that always guesses the most common answer. A useful model must beat it.</dd>
          </dl>
          <p class="muted tiny">Model file fingerprint (SHA-256): <span class="mono">{{ e.model_sha256 }}</span></p>
        </section>
      }
    }
  `,
})
export class ModelLabPage implements OnInit {
  private api = inject(ApiService);

  protected readonly ex = signal<SyntheticExample | null>(null);
  protected readonly error = signal('');
  protected readonly tech = signal(false);

  // Splits the validation report into { modelName: metrics }.
  private readonly blocks = computed(() => {
    const v = this.ex()?.validation ?? {};
    const out: Record<string, Metrics> = {};
    for (const [k, val] of Object.entries(v)) {
      if (val && typeof val === 'object' && !Array.isArray(val)) out[k] = val as Metrics;
    }
    return out;
  });

  // Turns 0.299 into 30 ("30 out of 100").
  protected readonly quality = computed(() => {
    const b = this.blocks();
    const modelKey = Object.keys(b).find((k) => k !== 'majority_baseline');
    const m = modelKey ? b[modelKey] : undefined;
    if (!m || typeof m['recall'] !== 'number' || typeof m['precision'] !== 'number' || typeof m['accuracy'] !== 'number') return null;
    const base = b['majority_baseline'];
    return {
      recall: Math.round(m['recall'] * 100),
      precision: Math.round(m['precision'] * 100),
      accuracy: Math.round(m['accuracy'] * 100),
      baselineAccuracy: base && typeof base['accuracy'] === 'number' ? Math.round(base['accuracy'] * 100) : null,
    };
  });

  protected readonly testedOn = computed(() => {
    const m = Object.values(this.blocks())[0];
    const cm = m?.['confusion_matrix_rows_actual_0_1_columns_predicted_0_1'] as unknown;
    return Array.isArray(cm) ? (cm as number[][]).flat().reduce((a, b) => a + b, 0) : 'several hundred';
  });

  // Builds sentences from the invented example's numbers.
  protected readonly story = computed(() => {
    const s = this.ex()?.sample;
    if (!s || !Object.keys(s).every((k) => k in INPUT_TEXT)) return null;
    const part = (k: string) => `${s[k]} ${INPUT_TEXT[k]}`;
    return {
      long: `${part('scheduled_doses_14d')}. Of these, ${s['taken_reports_14d']} ${INPUT_TEXT['taken_reports_14d']}, ${s['skipped_reports_14d']} ${INPUT_TEXT['skipped_reports_14d']} and ${s['unconfirmed_doses_14d']} ${INPUT_TEXT['unconfirmed_doses_14d']}`,
      short: `${part('taken_reports_3d')}, ${part('skipped_reports_3d')}, ${part('unconfirmed_doses_3d')}`,
    };
  });

  protected readonly table = computed(() => {
    const b = this.blocks();
    const models = Object.keys(b);
    if (!models.length) return null;
    const metrics = [...new Set(models.flatMap((m) => Object.keys(b[m]).filter((k) => typeof b[m][k] === 'number')))];
    return {
      models,
      rows: metrics.map((metric) => ({ metric, values: models.map((m) => (typeof b[m][metric] === 'number' ? b[m][metric].toFixed(3) : '-')) })),
    };
  });

  async ngOnInit(): Promise<void> {
    try {
      this.ex.set(await this.api.syntheticExample());
    } catch (e) {
      this.error.set(errorMessage(e));
    }
  }

  pct(x: number): number { return Math.round(x * 100); }
  keys(o: Record<string, number>): string[] { return Object.keys(o); }
  nice(k: string): string { return k.replace(/_/g, ' '); }
}
