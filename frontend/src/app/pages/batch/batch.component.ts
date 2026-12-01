import { Component, DestroyRef, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Batch, BatchItemStatus, BatchService } from '../../service/batch.service';
import { ThumbComponent } from '../../shared/thumb.component';

const STORAGE_KEY = 'lote-atual';

@Component({
  selector: 'app-batch',
  standalone: true,
  imports: [MatButtonModule, MatIconModule, MatProgressBarModule, MatProgressSpinnerModule, ThumbComponent],
  templateUrl: './batch.component.html',
  styleUrl: './batch.component.scss',
})
export class BatchComponent {
  private batchService = inject(BatchService);
  private destroyRef = inject(DestroyRef);

  file: File | null = null;
  dragging = false;
  sending = false;
  error = '';
  batch: Batch | null = null;

  readonly statusLabel: Record<BatchItemStatus, string> = {
    PENDENTE: 'Na fila',
    BAIXANDO: 'Baixando...',
    CONCLUIDO: 'Pronto',
    FALHOU: 'Falhou',
  };
  round(value: number): number {
    return Math.round(value);
  }

  pending(batch: Batch): number {
    return batch.itens.filter(i => i.status === 'PENDENTE').length;
  }

  downloading(batch: Batch): number {
    return batch.itens.filter(i => i.status === 'BAIXANDO').length;
  }

  isCsv(file: File): boolean {
    return /\.(csv|txt)$/i.test(file.name);
  }

  fileSize(bytes: number): string {
    return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} KB`;
  }

  constructor() {
    const saved = this.readSaved();
    if (saved) this.follow(saved);
  }

  get running(): boolean {
    return this.batch?.status === 'EM_ANDAMENTO';
  }

  get progress(): number {
    if (!this.batch?.total) return 0;
    return ((this.batch.concluidos + this.batch.falhas) / this.batch.total) * 100;
  }

  onFileInput(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.pick(input.files?.[0] ?? null);
    input.value = '';
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging = false;
    this.pick(event.dataTransfer?.files?.[0] ?? null);
  }

  private pick(file: File | null): void {
    this.error = '';
    if (file && !/\.(csv|xlsx|xlsm|txt)$/i.test(file.name)) {
      this.error = 'Envie um arquivo .xlsx ou .csv';
      return;
    }
    this.file = file;
  }

  send(): void {
    if (!this.file) return;
    this.sending = true;
    this.error = '';
    this.batchService.upload(this.file).subscribe({
      next: batch => {
        this.sending = false;
        this.file = null;
        this.batch = batch;
        this.save(batch.id);
        this.follow(batch.id);
      },
      error: err => {
        this.sending = false;
        this.error = err.error?.message ?? `Erro ${err.status}: não foi possível enviar a planilha`;
      },
    });
  }

  private follow(id: string): void {
    this.batchService.watch(id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: batch => (this.batch = batch),
      error: () => {
        this.batch = null;
        this.save(null);
      },
    });
  }

  zipUrl(): string {
    return this.batch ? this.batchService.zipUrl(this.batch.id) : '';
  }

  fileUrl(filePath: string): string {
    return this.batchService.fileUrl(filePath);
  }

  private readSaved(): string | null {
    try { return sessionStorage.getItem(STORAGE_KEY); } catch { return null; }
  }

  private save(id: string | null): void {
    try {
      if (id) sessionStorage.setItem(STORAGE_KEY, id);
      else sessionStorage.removeItem(STORAGE_KEY);
    } catch {}
  }
}
