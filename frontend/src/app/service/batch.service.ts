import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, switchMap, takeWhile, timer } from 'rxjs';

export type BatchItemStatus = 'PENDENTE' | 'BAIXANDO' | 'CONCLUIDO' | 'FALHOU';

export interface BatchItem {
  url: string;
  status: BatchItemStatus;
  titulo: string | null;
  filePath: string | null;
  erro: string | null;
  etapa: 'baixando' | 'convertendo' | null;
  progresso: number;
}

export interface Batch {
  id: string;
  arquivo: string;
  status: 'EM_ANDAMENTO' | 'CONCLUIDO';
  total: number;
  concluidos: number;
  falhas: number;
  itens: BatchItem[];
}

@Injectable({ providedIn: 'root' })
export class BatchService {
  private http = inject(HttpClient);
  private readonly api = '/api/lote';

  upload(file: File): Observable<Batch> {
    const form = new FormData();
    form.append('arquivo', file, file.name);
    return this.http.post<Batch>(this.api, form);
  }

  watch(id: string): Observable<Batch> {
    return timer(0, 1000).pipe(
      switchMap(() => this.http.get<Batch>(`${this.api}/${id}`)),
      takeWhile(batch => batch.status !== 'CONCLUIDO', true),
    );
  }

  zipUrl(id: string): string {
    return `${this.api}/${id}/zip`;
  }

  fileUrl(filePath: string): string {
    return '/api/download/' + filePath.split('/').map(encodeURIComponent).join('/');
  }
}
