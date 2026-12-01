import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { DownloadFormComponent } from '../../components/download-form/download-form.component';
import { StatusDisplayComponent } from '../../components/status-display/status-display.component';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [DownloadFormComponent, StatusDisplayComponent, RouterLink, MatIconModule],
  template: `
    <section class="page home">
      <header class="hero">
        <span class="eyebrow"><mat-icon>bolt</mat-icon>YouTube para MP3</span>
        <h1>Baixe o áudio de qualquer vídeo</h1>
        <p>Cole o link, clique em converter e o MP3 chega direto no seu computador.</p>
      </header>

      <app-download-form />
      <app-status-display />

      <div class="features">
        <div class="feature">
          <span class="feature-icon"><mat-icon>high_quality</mat-icon></span>
          <strong>Qualidade máxima</strong>
          <span>O áudio sai na melhor qualidade que o vídeo oferece.</span>
        </div>
        <a class="feature link" routerLink="/lote">
          <span class="feature-icon"><mat-icon>library_music</mat-icon></span>
          <strong>Vários de uma vez <mat-icon class="arrow">arrow_forward</mat-icon></strong>
          <span>Envie uma planilha com os links e baixe tudo num ZIP.</span>
        </a>
        <a class="feature link" routerLink="/relatorios">
          <span class="feature-icon"><mat-icon>insights</mat-icon></span>
          <strong>Histórico e relatórios <mat-icon class="arrow">arrow_forward</mat-icon></strong>
          <span>Veja o que foi baixado e exporte para Excel.</span>
        </a>
      </div>
    </section>
  `,
  styles: `
    :host { display: block; width: 100%; max-width: 680px; }
    .hero { text-align: center; margin: 0.5rem 0 1rem; }
    .hero h1 { font-size: clamp(1.9rem, 5vw, 2.75rem); font-weight: 700; letter-spacing: -0.035em; line-height: 1.1; }
    .hero p { color: var(--muted); font-size: 1.05rem; margin-top: 0.75rem; }
    .features { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.75rem; }
    .feature {
      display: flex; flex-direction: column; gap: 0.25rem; padding: 1rem;
      border: 1px solid var(--line); border-radius: 16px; background: rgba(255, 255, 255, 0.6);
      color: var(--muted); font-size: 0.85rem; text-decoration: none;
      transition: border-color 0.15s, background 0.15s, transform 0.15s;
    }
    .feature strong { display: flex; align-items: center; gap: 0.25rem; color: var(--ink); font-size: 0.92rem; font-weight: 600; }
    .feature-icon { display: grid; place-items: center; width: 34px; height: 34px; margin-bottom: 0.4rem; border-radius: 10px; background: var(--brand-100); color: var(--brand-600); }
    .feature-icon mat-icon { font-size: 19px; width: 19px; height: 19px; }
    .arrow { font-size: 16px; width: 16px; height: 16px; color: var(--brand-500); transition: transform 0.15s; }
    .link:hover { border-color: var(--brand-200); background: #fff; }
    .link:hover .arrow { transform: translateX(3px); }
    .link:focus-visible { outline: 2px solid var(--brand-500); outline-offset: 2px; }
    @media (max-width: 640px) { .features { grid-template-columns: 1fr; } }
  `,
})
export class HomeComponent {}
