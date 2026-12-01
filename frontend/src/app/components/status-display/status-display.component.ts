import { Component, inject } from '@angular/core';
import { AsyncPipe } from '@angular/common';
import { trigger, transition, animate, style } from '@angular/animations';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { DownloadJob, YoutubeDownloadService } from '../../service/youtube-download.service';
import { ThumbComponent } from '../../shared/thumb.component';

@Component({
  selector: 'app-status-display',
  standalone: true,
  animations: [
    trigger('statusAnimation', [
      transition(':enter', [
        style({ opacity: 0, transform: 'translateY(8px)' }),
        animate('220ms ease-out', style({ opacity: 1, transform: 'none' }))
      ]),
      transition(':leave', [animate('150ms ease-in', style({ opacity: 0 }))])
    ])
  ],
  imports: [AsyncPipe, MatButtonModule, MatIconModule, MatProgressBarModule, ThumbComponent],
  templateUrl: './status-display.component.html',
  styleUrls: ['./status-display.component.scss']
})
export class StatusDisplayComponent {
  downloadService = inject(YoutubeDownloadService);

  running(job: DownloadJob): boolean {
    return job.status === 'STARTING' || job.status === 'IN_PROGRESS';
  }

  tone(job: DownloadJob): string {
    return job.status === 'COMPLETED' ? 'ok' : job.status === 'FAILED' ? 'bad' : 'brand';
  }

  headline(job: DownloadJob): string {
    switch (job.etapa) {
      case 'baixando': return `Baixando do YouTube · ${Math.round(job.progresso / 0.9)}%`;
      case 'convertendo': return 'Convertendo para MP3...';
      case 'pronto': return 'Pronto! O download começou';
      case 'falhou': return 'Não foi possível converter';
      default: return 'Preparando...';
    }
  }

  detail(job: DownloadJob): string {
    if (job.status === 'FAILED') return job.erro || 'Confira o link e tente de novo.';
    if (job.status === 'COMPLETED') return 'Se o navegador perguntar, escolha onde salvar o MP3.';
    if (job.titulo) return job.titulo;
    return 'Buscando o vídeo...';
  }

  round(value: number): number {
    return Math.round(value);
  }

  clearStatus() {
    this.downloadService.clearStatus();
  }
}
