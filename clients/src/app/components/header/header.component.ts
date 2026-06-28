import { Component } from '@angular/core';

@Component({
  selector: 'app-header',
  standalone: true,
  template: `
    <header class="header">
      <div class="header-inner">
        <div class="brand">
          <div class="brand-icon">⚡</div>
          <div>
            <h1 class="brand-title">TACTICAL INTELLIGENCE</h1>
            <span class="brand-subtitle">4TH DOWN STRATEGY ENGINE</span>
          </div>
        </div>
        <div class="status-badge">
          <span class="status-dot"></span>
          <span class="status-text">SYSTEM ONLINE</span>
        </div>
      </div>
    </header>
  `,
  styles: [`
    .header {
      background: var(--surface-container-low);
      border-bottom: 1px solid var(--border-muted);
      padding: 16px 48px;
      position: sticky;
      top: 0;
      z-index: 100;
    }
    .header-inner {
      max-width: 1440px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .brand-icon {
      font-size: 24px;
      width: 40px;
      height: 40px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: var(--primary-container);
      border-radius: 4px;
    }
    .brand-title {
      font-family: 'Oswald', sans-serif;
      font-size: 20px;
      font-weight: 600;
      color: var(--field-white);
      margin: 0;
      letter-spacing: 0.01em;
    }
    .brand-subtitle {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 700;
      color: var(--on-surface-variant);
      letter-spacing: 0.1em;
    }
    .status-badge {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 6px 12px;
      background: var(--surface-container);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
    }
    .status-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--success-glow);
      box-shadow: 0 0 6px 2px var(--success-glow);
    }
    .status-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 700;
      color: var(--success-glow);
      letter-spacing: 0.1em;
    }
  `]
})
export class HeaderComponent {}
