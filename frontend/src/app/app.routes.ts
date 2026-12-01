import { Routes } from '@angular/router';
import { HomeComponent } from './pages/home/home.component';

export const routes: Routes = [
  { path: '', component: HomeComponent, title: 'YT Converter' },
  {
    path: 'lote',
    loadComponent: () => import('./pages/batch/batch.component').then(m => m.BatchComponent),
    title: 'Download em lote · YT Converter',
  },
  {
    path: 'relatorios',
    loadComponent: () => import('./pages/reports/reports.component').then(m => m.ReportsComponent),
    title: 'Relatórios · YT Converter',
  },
  { path: '**', redirectTo: '' },
];
