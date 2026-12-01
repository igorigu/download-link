import { Component, inject } from '@angular/core';
import { FormControl, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { YoutubeDownloadService } from '../../service/youtube-download.service';
import { ThumbComponent } from '../../shared/thumb.component';
import { youtubeId } from '../../shared/youtube';

@Component({
  selector: 'app-download-form',
  standalone: true,
  imports: [
    FormsModule,
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    ThumbComponent,
  ],
  templateUrl: './download-form.component.html',
  styleUrl: './download-form.component.scss'
})
export class DownloadFormComponent {
  private downloadService = inject(YoutubeDownloadService);

  urlControl = new FormControl('', [
    Validators.required,
    Validators.pattern(/^\s*(https?:\/\/)?((www|m|music)\.)?(youtube\.com|youtu\.be)\/.+/i)
  ]);

  isLoading = false;
  errorMessage = '';

  get hasPreview(): boolean {
    return this.urlControl.valid && !!youtubeId(this.urlControl.value);
  }

  clear(): void {
    this.urlControl.setValue('');
    this.errorMessage = '';
  }

  onSubmit() {
    if (this.urlControl.invalid || this.isLoading) return;

    this.isLoading = true;
    this.errorMessage = '';
    const url = this.urlControl.value!.trim();

    this.downloadService.startDownload(url).subscribe({
      next: job => {
        if (job.status === 'FAILED') {
          this.errorMessage = job.erro || 'O download falhou. Tente novamente.';
        }
      },
      error: (error) => {
        this.downloadService.clearStatus();
        if (error.error instanceof ErrorEvent) {
          this.errorMessage = error.error.message;
        } else if (error.error?.errors?.url) {
          this.errorMessage = 'Esse link não parece ser do YouTube.';
        } else if (error.error?.message) {
          this.errorMessage = error.error.message;
        } else {
          this.errorMessage = `Erro ${error.status}: ${error.statusText || 'servidor indisponível'}`;
        }
        this.isLoading = false;
      },
      complete: () => this.isLoading = false
    });
  }
}
