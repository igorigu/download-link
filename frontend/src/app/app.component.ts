import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, MatIconModule],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent {
  readonly year = new Date().getFullYear();
  readonly links = [
    { path: '/', label: 'Converter', icon: 'music_note', exact: true },
    { path: '/lote', label: 'Em lote', icon: 'library_music', exact: false },
    { path: '/relatorios', label: 'Relatórios', icon: 'insights', exact: false },
  ];
}
