import { Component, input } from '@angular/core';
import { PlayOption } from '../../models/api.models';
import { DecimalPipe, PercentPipe } from '@angular/common';

@Component({
  selector: 'app-results-dashboard',
  standalone: true,
  imports: [DecimalPipe, PercentPipe],
  template: `
    <div class="dashboard">
      <div class="dashboard-header">
        <span class="label-caps">PLAY OPTIONS — RANKED BY WPA</span>
      </div>
      @for (opt of options(); track opt.play_type) {
        <div class="option-card" [class.best]="$first">
          @if ($first) {
            <div class="best-badge">RECOMMENDED</div>
          }
          <div class="option-header">
            <span class="play-type">{{ formatPlayType(opt.play_type) }}</span>
            <span class="wpa" [class.positive]="opt.win_probability_delta > 0" [class.negative]="opt.win_probability_delta < 0">
              {{ opt.win_probability_delta > 0 ? '+' : '' }}{{ opt.win_probability_delta | number:'1.3-3' }} WPA
            </span>
          </div>
          <div class="metrics-row">
            <div class="metric">
              <span class="metric-label">SUCCESS</span>
              <span class="metric-value">{{ opt.success_rate | percent:'1.0-0' }}</span>
            </div>
            <div class="metric">
              <span class="metric-label">YARDS</span>
              <span class="metric-value">{{ opt.mean_yards | number:'1.1-1' }}</span>
            </div>
            <div class="metric">
              <span class="metric-label">TURNOVER</span>
              <span class="metric-value risk">{{ opt.turnover_rate | percent:'1.0-0' }}</span>
            </div>
            <div class="metric">
              <span class="metric-label">RISK</span>
              <span class="metric-value" [class.risk]="opt.risk_score > 0.5">{{ opt.risk_score | number:'1.2-2' }}</span>
            </div>
          </div>
          <div class="wpa-bar-container">
            <div class="wpa-bar" [style.width.%]="getBarWidth(opt.win_probability_delta)"></div>
          </div>
          <div class="ci-row">
            <span class="ci-label">CI:</span>
            <span class="ci-value">Yards [{{ opt.confidence_interval.yards_p10 | number:'1.1-1' }}, {{ opt.confidence_interval.yards_p90 | number:'1.1-1' }}]</span>
            <span class="ci-value">WPA [{{ opt.confidence_interval.wpa_p10 | number:'1.3-3' }}, {{ opt.confidence_interval.wpa_p90 | number:'1.3-3' }}]</span>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    .dashboard {
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .dashboard-header {
      margin-bottom: 4px;
    }
    .label-caps {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--primary);
    }
    .option-card {
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
      padding: 16px;
      position: relative;
    }
    .option-card.best {
      border-color: var(--tertiary);
      box-shadow: 0 0 12px rgba(233, 196, 0, 0.1);
    }
    .best-badge {
      position: absolute;
      top: 8px;
      right: 8px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: #000;
      background: var(--tertiary);
      padding: 2px 8px;
      border-radius: 4px;
    }
    .option-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;
    }
    .play-type {
      font-family: 'Oswald', sans-serif;
      font-size: 20px;
      font-weight: 500;
      color: var(--field-white);
    }
    .wpa {
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      font-weight: 500;
    }
    .wpa.positive { color: var(--success-glow); }
    .wpa.negative { color: var(--replay-red); }
    .metrics-row {
      display: flex;
      gap: 24px;
      margin-bottom: 12px;
    }
    .metric {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .metric-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--on-surface-variant);
    }
    .metric-value {
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      font-weight: 500;
      color: var(--field-white);
    }
    .metric-value.risk { color: var(--replay-red); }
    .wpa-bar-container {
      height: 4px;
      background: var(--border-muted);
      border-radius: 2px;
      margin-bottom: 8px;
      overflow: hidden;
    }
    .wpa-bar {
      height: 100%;
      background: var(--success-glow);
      border-radius: 2px;
      transition: width 0.3s ease;
    }
    .ci-row {
      display: flex;
      gap: 12px;
      align-items: center;
    }
    .ci-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      color: var(--on-surface-variant);
      letter-spacing: 0.1em;
    }
    .ci-value {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      color: var(--outline);
    }
  `]
})
export class ResultsDashboardComponent {
  options = input.required<PlayOption[]>();

  formatPlayType(type: string): string {
    return type.replace(/_/g, ' ').toUpperCase();
  }

  getBarWidth(wpa: number): number {
    return Math.min(Math.max((wpa + 0.1) / 0.2 * 100, 5), 100);
  }
}
