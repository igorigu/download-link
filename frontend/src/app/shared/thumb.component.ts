import { Component, computed, input, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { thumbnailUrl } from './youtube';

@Component({
  selector: 'app-thumb',
  standalone: true,
  imports: [MatIconModule],
  host: { class: 'thumb', '[style.width.px]': 'width()' },
  template: `
    <mat-icon aria-hidden="true">music_note</mat-icon>
    @if (src() && !failed()) {
      <img [src]="src()" alt="" loading="lazy" (error)="failed.set(true)" />
    }
  `,
})
export class ThumbComponent {
  url = input<string | null | undefined>(null);
  width = input(64);
  src = computed(() => thumbnailUrl(this.url()));
  failed = signal(false);
}
