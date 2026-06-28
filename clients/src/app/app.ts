import { Component, signal } from '@angular/core';
import { HeaderComponent } from './components/header/header.component';
import { SimulationFormComponent } from './components/simulation-form/simulation-form.component';
import { ResultsDashboardComponent } from './components/results-dashboard/results-dashboard.component';
import { RunViewerComponent } from './components/run-viewer/run-viewer.component';
import { ApiService } from './services/api.service';
import { GameSituation, PlayOption } from './models/api.models';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [HeaderComponent, SimulationFormComponent, ResultsDashboardComponent, RunViewerComponent],
  template: `
    <app-header />
    <main class="main-content">
      <div class="layout">
        <section class="input-section">
          <app-simulation-form
            (quickEval)="onQuickEval($event)"
            (fullRun)="onFullRun($event)"
          />
        </section>

        <section class="output-section">
          @if (loading()) {
            <div class="loading-state">
              <span class="loading-dot"></span>
              <span class="loading-text">PROCESSING...</span>
            </div>
          }

          @if (quickEvalResults().length > 0) {
            <app-results-dashboard [options]="quickEvalResults()" />
          }

          @if (activeRunId()) {
            <app-run-viewer [runId]="activeRunId()!" />
          }

          @if (!loading() && quickEvalResults().length === 0 && !activeRunId()) {
            <div class="empty-state">
              <div class="empty-icon">🏈</div>
              <p class="empty-title">Configure a game situation</p>
              <p class="empty-desc">Use Quick Eval for instant results or Full Simulation for the complete agent loop.</p>
            </div>
          }
        </section>
      </div>
    </main>
  `,
  styles: [`
    .main-content {
      position: relative;
      z-index: 1;
      max-width: 1440px;
      margin: 0 auto;
      padding: 32px 48px;
    }
    .layout {
      display: grid;
      grid-template-columns: 380px 1fr;
      gap: 32px;
      align-items: start;
    }
    @media (max-width: 900px) {
      .layout {
        grid-template-columns: 1fr;
      }
    }
    .output-section {
      min-height: 300px;
    }
    .loading-state {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 20px;
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
    }
    .loading-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--tertiary);
      animation: pulse-dot 1.5s ease-in-out infinite;
    }
    .loading-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--tertiary);
    }
    .empty-state {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 64px 20px;
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
      text-align: center;
    }
    .empty-icon { font-size: 48px; margin-bottom: 16px; }
    .empty-title {
      font-family: 'Oswald', sans-serif;
      font-size: 24px;
      font-weight: 600;
      color: var(--field-white);
      margin: 0 0 8px;
    }
    .empty-desc {
      font-family: 'Inter', sans-serif;
      font-size: 14px;
      color: var(--on-surface-variant);
      margin: 0;
      max-width: 400px;
    }
    @keyframes pulse-dot {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.4; }
    }
  `]
})
export class App {
  quickEvalResults = signal<PlayOption[]>([]);
  activeRunId = signal<string | null>(null);
  loading = signal(false);

  constructor(private api: ApiService) {}

  onQuickEval(situation: GameSituation) {
    this.loading.set(true);
    this.activeRunId.set(null);
    this.quickEvalResults.set([]);

    this.api.quickEval(situation).subscribe({
      next: (res) => {
        this.quickEvalResults.set(res.options);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
      }
    });
  }

  onFullRun(situation: GameSituation) {
    this.loading.set(true);
    this.quickEvalResults.set([]);
    this.activeRunId.set(null);

    this.api.startRun(situation).subscribe({
      next: (res) => {
        this.activeRunId.set(res.run_id);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
      }
    });
  }
}
