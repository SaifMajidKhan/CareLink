import { Component, effect, inject, input, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../../core/api.service';
import { errorMessage } from '../../../core/api-error';
import { Skeleton } from '../../../shared/skeleton';
import { Note } from '../../../core/models';
import { ToastService } from '../../../shared/toast';

// Care notes on this connection. The patient can read them in the app.
@Component({
  selector: 'app-notes-panel',
  imports: [DatePipe, FormsModule, Skeleton],
  template: `
    <section class="card">
      <h2>Notes</h2>
      <p class="muted small">The patient can see these notes. Do not write treatment changes here; contact the patient's doctor.</p>

      <form (ngSubmit)="add()">
        <textarea name="text" rows="3" maxlength="2000" [(ngModel)]="text" placeholder="Write a short note for the patient's care record"></textarea>
        <div class="row-end">
          <span class="muted tiny">{{ text.length }}/2000</span>
          <button class="btn btn-primary" type="submit" [disabled]="saving() || !text.trim()">{{ saving() ? 'Saving...' : 'Add note' }}</button>
        </div>
      </form>

      @if (error()) {
        <p class="banner banner-error" role="alert">{{ error() }}</p>
      }
      @if (notes() === null) {
        <app-skeleton />
      } @else if (notes()!.length === 0) {
        <p class="empty">No notes yet.</p>
      } @else {
        <ul class="note-list">
          @for (n of notes(); track n.id) {
            <li>
              <div class="note-meta"><strong>{{ n.author }}</strong> &middot; {{ n.received_at | date: 'd MMM y, HH:mm' }}</div>
              <p class="note-text">{{ n.text }}</p>
            </li>
          }
        </ul>
      }
    </section>
  `,
})
export class NotesPanel {
  private api = inject(ApiService);
  readonly connectionId = input.required<string>();

  protected readonly notes = signal<Note[] | null>(null);
  protected readonly error = signal('');
  protected readonly saving = signal(false);
  protected text = '';
  private toast = inject(ToastService);

  constructor() {
    effect(() => {
      this.load(this.connectionId());
    });
  }

  private async load(connectionId: string): Promise<void> {
    try {
      this.notes.set(await this.api.notes(connectionId));
    } catch (e) {
      this.notes.set([]);
      this.error.set(errorMessage(e));
    }
  }

  async add(): Promise<void> {
    this.saving.set(true);
    this.error.set('');
    try {
      await this.api.addNote(this.connectionId(), this.text.trim());
      this.text = '';
      this.toast.show('Note saved');
      await this.load(this.connectionId());
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.saving.set(false);
    }
  }
}
