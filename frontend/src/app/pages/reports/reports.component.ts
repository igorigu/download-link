import { Component, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { forkJoin } from 'rxjs';
import { HistoryRange, HistoryRow, Report, ReportService } from '../../service/report.service';
import { ThumbComponent } from '../../shared/thumb.component';

type Day = Report['porDia'][number];

interface CleanupOption {
  label: string;
  icon: string;
  range: HistoryRange;
}

function daysAgo(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

@Component({
  selector: 'app-reports',
  standalone: true,
  imports: [MatButtonModule, MatIconModule, MatMenuModule, MatProgressSpinnerModule, ThumbComponent],
  templateUrl: './reports.component.html',
  styleUrl: './reports.component.scss',
})
export class ReportsComponent {
  private reportService = inject(ReportService);

  readonly periods = [
    { dias: 7, label: '7 dias' },
    { dias: 30, label: '30 dias' },
    { dias: 90, label: '90 dias' },
    { dias: 0, label: 'Tudo' },
  ];

  dias = 30;
  loading = false;
  error = '';
  report: Report | null = null;
  recent: HistoryRow[] = [];
  historyTotal = 0;
  chartMax = 1;
  topMax = 1;
  hovered: Day | null = null;

  constructor() {
    this.load();
  }

  setPeriod(dias: number): void {
    if (dias === this.dias) return;
    this.dias = dias;
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    forkJoin({
      report: this.reportService.report(this.dias),
      history: this.reportService.history(this.dias),
    }).subscribe({
      next: ({ report, history }) => {
        this.report = report;
        this.recent = history.slice(0, 20);
        this.historyTotal = history.length;
        this.chartMax = this.niceMax(Math.max(0, ...report.porDia.map(d => d.total)));
        this.topMax = Math.max(1, ...report.maisBaixadas.map(m => m.downloads));
        this.hovered = null;
        this.loading = false;
      },
      error: err => {
        this.error = err.error?.message ?? 'Não foi possível carregar o relatório. O servidor está rodando?';
        this.loading = false;
      },
    });
  }

  pendingCleanup: (CleanupOption & { count: number }) | null = null;
  cleaning = false;
  notice = '';

  cleanupOptions(): CleanupOption[] {
    const options: CleanupOption[] = [
      { label: 'Mais antigos que 30 dias', icon: 'history_toggle_off', range: { ate: daysAgo(30) } },
      { label: 'Mais antigos que 90 dias', icon: 'history_toggle_off', range: { ate: daysAgo(90) } },
    ];
    if (this.report?.periodoDias) {
      const r = this.report;
      options.push({
        label: `Período exibido (${this.shortDate(r.inicio)} a ${this.shortDate(r.fim)})`,
        icon: 'date_range',
        range: { de: r.inicio, ate: r.fim },
      });
    }
    options.push({ label: 'Todo o histórico', icon: 'delete_forever', range: { tudo: true } });
    return options;
  }

  askCleanup(option: CleanupOption): void {
    this.notice = '';
    this.reportService.countHistory(option.range).subscribe({
      next: ({ registros }) => (this.pendingCleanup = { ...option, count: registros }),
      error: err => (this.error = err.error?.message ?? 'Não foi possível consultar o histórico'),
    });
  }

  confirmCleanup(): void {
    const pending = this.pendingCleanup;
    if (!pending) return;
    this.cleaning = true;
    this.reportService.deleteHistory(pending.range).subscribe({
      next: ({ apagados }) => {
        this.cleaning = false;
        this.pendingCleanup = null;
        this.notice = `${apagados} ${apagados === 1 ? 'registro apagado' : 'registros apagados'}.`;
        this.load();
      },
      error: err => {
        this.cleaning = false;
        this.error = err.error?.message ?? 'Não foi possível apagar';
      },
    });
  }

  historyCsv(): string { return this.reportService.historyExportUrl('csv', this.dias); }
  historyXlsx(): string { return this.reportService.historyExportUrl('xlsx', this.dias); }
  reportXlsx(): string { return this.reportService.reportExportUrl(this.dias); }

  periodText(r: Report): string {
    const range = `${this.date(r.inicio)} a ${this.date(r.fim)}`;
    return r.periodoDias ? `Últimos ${r.periodoDias} dias · ${range}` : `Todo o histórico · ${range}`;
  }

  readout(r: Report): string {
    if (this.hovered) {
      const d = this.hovered;
      const falhas = d.falhas ? `, ${d.falhas} com falha` : '';
      return `${this.date(d.data)}: ${d.total} download${d.total === 1 ? '' : 's'}${falhas}`;
    }
    const avg = r.porDia.length ? r.total / r.porDia.length : 0;
    return `Média de ${this.num(avg)} por dia`;
  }

  successRate(r: Report): number {
    return r.total ? (r.sucessos / r.total) * 100 : 0;
  }

  private niceMax(value: number): number {
    if (value <= 4) return Math.max(value, 1) <= 2 ? 2 : 4;
    const pow = 10 ** Math.floor(Math.log10(value));
    const step = [1, 2, 2.5, 5, 10].map(s => s * pow).find(s => s * 4 >= value) ?? 10 * pow;
    return step * 4;
  }

  pct(value: number): number {
    return (value / this.chartMax) * 100;
  }

  showLabel(index: number, length: number): boolean {
    if (length <= 10) return true;
    const step = Math.ceil(length / 6);
    return index === length - 1 || (index % step === 0 && length - 1 - index >= step / 2);
  }

  num(value: number | null | undefined, digits = 1): string {
    if (value === null || value === undefined) return '—';
    return value.toLocaleString('pt-BR', { maximumFractionDigits: digits });
  }

  mb(value: number): string {
    return value >= 1024 ? `${this.num(value / 1024)} GB` : `${this.num(value, 0)} MB`;
  }

  duration(seconds: number | null): string {
    if (!seconds) return '—';
    const s = Math.round(seconds);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }

  date(iso: string): string {
    const [y, m, d] = iso.split('-');
    return `${d}/${m}/${y}`;
  }

  shortDate(iso: string): string {
    const [, m, d] = iso.split('-');
    return `${d}/${m}`;
  }

  when(value: string): [string, string] {
    const [day, time = ''] = value.split(' ');
    return [day, time.slice(0, 5)];
  }
}
