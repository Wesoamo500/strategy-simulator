import { Component, output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { GameSituation } from '../../models/api.models';

@Component({
  selector: 'app-simulation-form',
  standalone: true,
  imports: [FormsModule],
  template: `
    <div class="form-card">
      <div class="form-header">
        <span class="label-caps">GAME SITUATION</span>
      </div>
      <div class="form-grid">
        <div class="field">
          <label>DOWN</label>
          <select [(ngModel)]="situation.down">
            @for (d of [1,2,3,4]; track d) {
              <option [value]="d">{{d}}</option>
            }
          </select>
        </div>
        <div class="field">
          <label>DISTANCE</label>
          <input type="number" [(ngModel)]="situation.distance" min="1" max="40">
        </div>
        <div class="field">
          <label>YARDLINE</label>
          <input type="number" [(ngModel)]="situation.yardline" min="1" max="99">
        </div>
        <div class="field">
          <label>QUARTER</label>
          <select [(ngModel)]="situation.quarter">
            @for (q of [1,2,3,4,5]; track q) {
              <option [value]="q">{{q === 5 ? 'OT' : q}}</option>
            }
          </select>
        </div>
        <div class="field">
          <label>SECONDS LEFT</label>
          <input type="number" [(ngModel)]="situation.seconds_remaining" min="0" max="3600">
        </div>
        <div class="field">
          <label>SCORE DIFF</label>
          <input type="number" [(ngModel)]="situation.score_differential" min="-60" max="60">
        </div>
        <div class="field">
          <label>YOUR TIMEOUTS</label>
          <select [(ngModel)]="situation.timeouts_remaining">
            @for (t of [0,1,2,3]; track t) {
              <option [value]="t">{{t}}</option>
            }
          </select>
        </div>
        <div class="field">
          <label>OPP TIMEOUTS</label>
          <select [(ngModel)]="situation.opponent_timeouts">
            @for (t of [0,1,2,3]; track t) {
              <option [value]="t">{{t}}</option>
            }
          </select>
        </div>
        <div class="field">
          <label>OPPONENT</label>
          <input type="text" [(ngModel)]="situation.opponent_team" placeholder="e.g. KC">
        </div>
        <div class="field">
          <label>HOME?</label>
          <select [(ngModel)]="situation.is_home">
            <option [ngValue]="true">Yes</option>
            <option [ngValue]="false">No</option>
          </select>
        </div>
      </div>
      <div class="form-actions">
        <button class="btn-primary" (click)="onQuickEval()">⚡ QUICK EVAL</button>
        <button class="btn-secondary" (click)="onFullRun()">▶ FULL SIMULATION</button>
      </div>
    </div>
  `,
  styles: [`
    .form-card {
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
      padding: 20px;
    }
    .form-header {
      margin-bottom: 16px;
    }
    .label-caps {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--primary);
    }
    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }
    .field label {
      display: block;
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--on-surface-variant);
      margin-bottom: 4px;
    }
    .field input, .field select {
      width: 100%;
      background: var(--surface-container-lowest);
      border: 1px solid var(--secondary-container);
      border-radius: 4px;
      color: var(--field-white);
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      padding: 8px 10px;
      outline: none;
      transition: border-color 0.2s;
    }
    .field input:focus, .field select:focus {
      border-color: var(--tertiary);
      box-shadow: inset 0 0 4px rgba(233, 196, 0, 0.15);
    }
    .form-actions {
      display: flex;
      gap: 12px;
    }
    .btn-primary {
      background: var(--tertiary);
      color: #000;
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.05em;
      border: none;
      border-radius: 4px;
      padding: 10px 20px;
      cursor: pointer;
      transition: opacity 0.2s;
    }
    .btn-primary:hover { opacity: 0.9; }
    .btn-secondary {
      background: transparent;
      color: var(--field-white);
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.05em;
      border: 1px solid var(--field-white);
      border-radius: 4px;
      padding: 10px 20px;
      cursor: pointer;
      transition: background 0.2s;
    }
    .btn-secondary:hover { background: rgba(248,249,250,0.05); }
  `]
})
export class SimulationFormComponent {
  quickEval = output<GameSituation>();
  fullRun = output<GameSituation>();

  situation: GameSituation = {
    down: 4,
    distance: 2,
    yardline: 38,
    quarter: 4,
    seconds_remaining: 120,
    score_differential: -4,
    timeouts_remaining: 2,
    opponent_timeouts: 3,
    opponent_team: null,
    is_home: true,
    max_iterations: 5,
  };

  onQuickEval() {
    this.quickEval.emit({ ...this.situation });
  }

  onFullRun() {
    this.fullRun.emit({ ...this.situation });
  }
}
