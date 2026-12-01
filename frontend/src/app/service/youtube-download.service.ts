import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { BehaviorSubject, Observable, switchMap, takeWhile, tap, timer } from 'rxjs';

export type DownloadStatus = 'STARTING' | 'IN_PROGRESS' | 'COMPLETED' | 'FAILED';
export type DownloadStage = 'na_fila' | 'baixando' | 'convertendo' | 'pronto' | 'falhou';

export interface DownloadJob {
  id: string;
  url: string;
  status: DownloadStatus;
  etapa: DownloadStage;
  progresso: number;
  titulo: string | null;
  duracao: number | null;
  filePath: string | null;
  erro: string | null;
}

@Injectable({ providedIn: 'root' })
export class YoutubeDownloadService {
  private http = inject(HttpClient);
  private jobSubject = new BehaviorSubject<DownloadJob | null>(null);

  private readonly API_BASE_URL = '/api';

  job$ = this.jobSubject.asObservable();

  startDownload(url: string): Observable<DownloadJob> {
    return this.http.post<DownloadJob>(`${this.API_BASE_URL}/download`, { url }).pipe(
      tap(job => this.jobSubject.next(job)),
      switchMap(job => this.watch(job.id)),
      tap(job => {
        this.jobSubject.next(job);
        if (job.status === 'COMPLETED' && job.filePath) this.downloadFile(job.filePath);
      }),
    );
  }

  private watch(id: string): Observable<DownloadJob> {
    return timer(400, 700).pipe(
      switchMap(() => this.http.get<DownloadJob>(`${this.API_BASE_URL}/download/${id}`)),
      takeWhile(job => job.status === 'STARTING' || job.status === 'IN_PROGRESS', true),
    );
  }

  downloadFile(filePath: string): void {
    const parts = filePath.split('/');
    const a = document.createElement('a');
    a.href = `${this.API_BASE_URL}/download/` + parts.map(encodeURIComponent).join('/');
    a.download = parts[parts.length - 1] || 'audio.mp3';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  clearStatus(): void {
    this.jobSubject.next(null);
  }
}
