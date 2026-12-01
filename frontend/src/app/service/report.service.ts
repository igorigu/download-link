import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

export interface Report {
  periodoDias: number | null;
  inicio: string;
  fim: string;
  total: number;
  sucessos: number;
  falhas: number;
  taxaFalha: number;
  tempoMedioConversao: number | null;
  duracaoMedia: number | null;
  tamanhoTotalMb: number;
  maisBaixadas: { titulo: string | null; link: string; downloads: number }[];
  porDia: { data: string; total: number; sucessos: number; falhas: number }[];
}

export interface HistoryRow {
  'Data': string;
  'Link': string;
  'Título': string | null;
  'Duração': string | null;
  'Tamanho (MB)': number | null;
  'Resultado': 'Sucesso' | 'Falha';
  'Erro': string | null;
  'Tempo de conversão (s)': number | null;
  'Lote': string | null;
}

@Injectable({ providedIn: 'root' })
export class ReportService {
  private http = inject(HttpClient);

  report(dias: number): Observable<Report> {
    return this.http.get<Report>('/api/relatorio', { params: { dias } });
  }

  history(dias: number): Observable<HistoryRow[]> {
    return this.http.get<HistoryRow[]>('/api/historico', { params: { dias } });
  }

  historyExportUrl(formato: 'csv' | 'xlsx', dias: number): string {
    return `/api/historico?formato=${formato}&dias=${dias}`;
  }

  reportExportUrl(dias: number): string {
    return `/api/relatorio?formato=xlsx&dias=${dias}`;
  }

  countHistory(range: HistoryRange): Observable<{ registros: number }> {
    return this.http.get<{ registros: number }>('/api/historico/contagem', { params: rangeParams(range) });
  }

  deleteHistory(range: HistoryRange): Observable<{ apagados: number }> {
    return this.http.delete<{ apagados: number }>('/api/historico', { params: rangeParams(range) });
  }
}

export interface HistoryRange {
  de?: string;
  ate?: string;
  tudo?: boolean;
}

function rangeParams(range: HistoryRange): Record<string, string> {
  const params: Record<string, string> = {};
  if (range.de) params['de'] = range.de;
  if (range.ate) params['ate'] = range.ate;
  if (range.tudo) params['tudo'] = 'true';
  return params;
}
