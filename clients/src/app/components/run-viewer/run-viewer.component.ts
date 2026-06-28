import { Component, input, OnInit, OnDestroy, signal } from '@angular/core';
import { Subscription } from 'rxjs';
import { ApiService } from '../../services/api.service';
import { RunEvent, RunState, RunStatus } from '../../models/api.models';
import { UpperCasePipe, NgClass } from '@angular/common';

interface NodeState {
  id: string;
  label: string;
  icon: string;
  status: 'idle' | 'active' | 'done' | 'failed';
  iterations: number;
  lastSummary: string;
}

@Component({
  selector: 'app-run-viewer',
  standalone: true,
  imports: [UpperCasePipe, NgClass],
  template: `
    <div class="orchestration-container">
      <!-- Status Bar -->
      <div class="status-bar">
        <div class="run-meta">
          <span class="label-caps">AGENT ORCHESTRATION</span>
          <span class="run-id-text">{{ runId() | uppercase }}</span>
        </div>
        <div class="status-pill" [ngClass]="status()">
          <span class="status-dot-sm"></span>
          <span>{{ status() | uppercase }}</span>
        </div>
      </div>

      <!-- Cyclic Graph -->
      <div class="graph-section">
        <svg class="cycle-svg" viewBox="0 0 520 450" xmlns="http://www.w3.org/2000/svg">
          <!-- Marker definitions -->
          <defs>
            <marker id="arrow-default" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">
              <path d="M 0 0 L 10 4 L 0 8 Z" fill="var(--outline-variant)" />
            </marker>
            <marker id="arrow-active" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">
              <path d="M 0 0 L 10 4 L 0 8 Z" fill="var(--tertiary)" />
            </marker>
            <marker id="arrow-traversed" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">
              <path d="M 0 0 L 10 4 L 0 8 Z" fill="var(--success-glow)" />
            </marker>
          </defs>

          <!-- Nodes drawn first (background layer) -->

          <!-- COACH Node -->
          <g class="node-group" [ngClass]="nodeState('coach').status">
            @if (nodeState('coach').status === 'active') {
              <circle cx="130" cy="110" r="58" class="pulse-ring" />
            }
            <circle cx="130" cy="110" r="52" class="node-circle" />
            <image href="coach_icon_badge.svg" x="93" y="73" width="74" height="74" />
            <text class="node-label" x="130" y="176">COACH</text>
          </g>

          <!-- SIMULATE Node -->
          <g class="node-group" [ngClass]="nodeState('simulate').status">
            @if (nodeState('simulate').status === 'active') {
              <circle cx="400" cy="110" r="58" class="pulse-ring" />
            }
            <circle cx="400" cy="110" r="52" class="node-circle" />
            <image href="simulate_icon_badge.svg" x="363" y="73" width="74" height="74" />
            <text class="node-label" x="400" y="176">SIMULATE</text>
          </g>

          <!-- CRITIC Node -->
          <g class="node-group" [ngClass]="nodeState('critic').status">
            @if (nodeState('critic').status === 'active') {
              <circle cx="365" cy="310" r="58" class="pulse-ring" />
            }
            <circle cx="365" cy="310" r="52" class="node-circle" />
            <image href="critic_icon_badge.svg" x="328" y="273" width="74" height="74" />
            <text class="node-label" x="365" y="376">CRITIC</text>
          </g>

          <!-- REPORT Node -->
          <g class="node-group" [ngClass]="nodeState('report').status">
            @if (nodeState('report').status === 'active') {
              <circle cx="215" cy="380" r="48" class="pulse-ring" />
            }
            <circle cx="215" cy="380" r="42" class="node-circle" />
            <image href="report_icon_badge.svg" x="185" y="350" width="60" height="60" />
            <text class="node-label" x="215" y="434">REPORT</text>
          </g>

          <!-- Edges drawn on top so arrows are visible -->

          <!-- Edge: Coach → Simulate -->
          <path class="edge-path" [ngClass]="{'edge-active': isEdgeActive('coach', 'simulate'), 'edge-traversed': isEdgeTraversed('coach', 'simulate')}"
                [attr.marker-end]="isEdgeActive('coach', 'simulate') ? 'url(#arrow-active)' : isEdgeTraversed('coach', 'simulate') ? 'url(#arrow-traversed)' : 'url(#arrow-default)'"
                d="M 182 82 C 230 40, 330 40, 350 82" />
          <text class="edge-label" x="270" y="38">propose</text>

          <!-- Edge: Simulate → Critic -->
          <path class="edge-path" [ngClass]="{'edge-active': isEdgeActive('simulate', 'critic'), 'edge-traversed': isEdgeTraversed('simulate', 'critic')}"
                [attr.marker-end]="isEdgeActive('simulate', 'critic') ? 'url(#arrow-active)' : isEdgeTraversed('simulate', 'critic') ? 'url(#arrow-traversed)' : 'url(#arrow-default)'"
                d="M 440 150 C 470 210, 450 270, 410 295" />
          <text class="edge-label" x="462" y="225">evaluate</text>

          <!-- Edge: Critic → Coach (revision loop) -->
          <path class="edge-path" [ngClass]="{'edge-active': isEdgeActive('critic', 'coach'), 'edge-traversed': isEdgeTraversed('critic', 'coach')}"
                [attr.marker-end]="isEdgeActive('critic', 'coach') ? 'url(#arrow-active)' : isEdgeTraversed('critic', 'coach') ? 'url(#arrow-traversed)' : 'url(#arrow-default)'"
                d="M 315 325 C 225 370, 60 300, 85 160" />
          <text class="edge-label" x="120" y="310">revise</text>

          <!-- Edge: Critic → Report -->
          <path class="edge-path" [ngClass]="{'edge-active': isEdgeActive('critic', 'report'), 'edge-traversed': isEdgeTraversed('critic', 'report')}"
                [attr.marker-end]="isEdgeActive('critic', 'report') ? 'url(#arrow-active)' : isEdgeTraversed('critic', 'report') ? 'url(#arrow-traversed)' : 'url(#arrow-default)'"
                d="M 325 350 C 305 368, 278 378, 258 380" />
          <text class="edge-label" x="305" y="388">approve</text>

          <!-- Iteration counter in center -->
          @if (currentIteration() > 0) {
            <text class="iteration-badge" x="265" y="220">
              ITER {{ currentIteration() }}
            </text>
          }
        </svg>
      </div>

      <!-- Live Feed Panel -->
      <div class="feed-panel">
        <div class="feed-header">
          <span class="label-caps">LIVE FEED</span>
          <span class="event-count">{{ events().length }} events</span>
        </div>
        <div class="feed-scroll">
          @for (event of events(); track event.sequence) {
            <div class="feed-item" [ngClass]="event.node">
              <div class="feed-dot-col">
                <span class="feed-dot" [ngClass]="event.node"></span>
                @if (!$last) {
                  <span class="feed-line"></span>
                }
              </div>
              <div class="feed-content">
                <div class="feed-meta">
                  <span class="feed-node">{{ event.node | uppercase }}</span>
                  <span class="feed-time">{{ event.created_at }}</span>
                </div>
                <p class="feed-summary">{{ event.summary }}</p>
              </div>
            </div>
          }
        </div>
      </div>

      <!-- Final Report -->
      @if (finalReport()) {
        <div class="report-card">
          <div class="report-header">
            <span class="label-caps">FINAL DECISION</span>
            <span class="converged-badge">✓ CONVERGED</span>
          </div>
          <div class="report-body">
            <div class="decision-hero">
              <span class="decision-play">{{ finalReport()!['decision'] }}</span>
              <span class="decision-formation">{{ finalReport()!['formation'] }}</span>
            </div>
            <p class="decision-rationale">{{ finalReport()!['rationale'] }}</p>
            @if (hasSimulationData()) {
              <div class="report-metrics">
                <div class="rmetric">
                  <span class="rm-label">WPA</span>
                  <span class="rm-value positive">{{ formatWpa(getSimulation()['win_probability_delta']) }}</span>
                </div>
                <div class="rmetric">
                  <span class="rm-label">SUCCESS</span>
                  <span class="rm-value">{{ toPercent(getSimulation()['success_rate']) }}</span>
                </div>
                <div class="rmetric">
                  <span class="rm-label">YARDS</span>
                  <span class="rm-value">{{ getSimulation()['mean_yards'] ?? '—' }}</span>
                </div>
                <div class="rmetric">
                  <span class="rm-label">RISK</span>
                  <span class="rm-value risk">{{ getSimulation()['risk_score'] ?? '—' }}</span>
                </div>
              </div>
            }
            @if (finalReport()!['critic_verdict']) {
              <div class="critic-summary">
                <span class="label-caps">CRITIC VERDICT</span>
                <p>{{ finalReport()!['critic_verdict'] }}</p>
              </div>
            }
          </div>
        </div>
      }

      <!-- Error -->
      @if (error()) {
        <div class="error-card">
          <span class="label-caps" style="color: var(--replay-red)">ERROR</span>
          <p class="error-text">{{ error() }}</p>
        </div>
      }
    </div>
  `,
  styles: [`
    .orchestration-container {
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    /* Status Bar */
    .status-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 16px;
      background: var(--surface-container-low);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
    }
    .run-meta {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .run-id-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      color: var(--outline);
    }
    .label-caps {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--primary);
    }
    .status-pill {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 4px 12px;
      border-radius: 20px;
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.1em;
      border: 1px solid;
    }
    .status-pill.running {
      color: var(--tertiary);
      border-color: var(--tertiary);
      background: rgba(233, 196, 0, 0.08);
    }
    .status-pill.completed {
      color: var(--success-glow);
      border-color: var(--success-glow);
      background: rgba(64, 145, 108, 0.08);
    }
    .status-pill.failed {
      color: var(--replay-red);
      border-color: var(--replay-red);
      background: rgba(217, 4, 41, 0.08);
    }
    .status-dot-sm {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: currentColor;
    }
    .status-pill.running .status-dot-sm {
      animation: pulse-dot 1.5s ease-in-out infinite;
    }

    /* Graph Section */
    .graph-section {
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
      padding: 20px;
      display: flex;
      justify-content: center;
    }
    .cycle-svg {
      width: 100%;
      max-width: 540px;
      height: auto;
      min-height: 340px;
    }

    /* SVG Nodes */
    .node-circle {
      fill: var(--surface-container-low);
      stroke: var(--outline-variant);
      stroke-width: 2;
      transition: stroke 0.3s, stroke-width 0.3s, filter 0.3s;
    }
    .node-group.active .node-circle {
      stroke: var(--tertiary);
      stroke-width: 3;
      filter: drop-shadow(0 0 10px rgba(233, 196, 0, 0.6));
    }
    .node-group.done .node-circle {
      stroke: var(--success-glow);
      stroke-width: 2.5;
      filter: drop-shadow(0 0 6px rgba(64, 145, 108, 0.4));
    }
    .node-group.failed .node-circle {
      stroke: var(--replay-red);
      stroke-width: 2.5;
      filter: drop-shadow(0 0 6px rgba(217, 4, 41, 0.4));
    }
    .pulse-ring {
      fill: none;
      stroke: var(--tertiary);
      stroke-width: 2;
      opacity: 0;
      animation: svg-pulse 2s ease-out infinite;
    }
    .node-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      fill: var(--on-surface-variant);
      text-anchor: middle;
    }
    .node-group.active .node-label {
      fill: var(--tertiary);
    }
    .node-group.done .node-label {
      fill: var(--success-glow);
    }

    /* SVG Edges */
    .edge-path {
      fill: none;
      stroke: var(--outline-variant);
      stroke-width: 1.5;
      stroke-dasharray: 6 4;
      transition: stroke 0.3s, stroke-width 0.3s;
    }
    .edge-path.edge-active {
      stroke: var(--tertiary);
      stroke-width: 2.5;
      stroke-dasharray: 8 4;
      animation: edge-flow 0.6s linear infinite;
    }
    .edge-path.edge-traversed:not(.edge-active) {
      stroke: var(--success-glow);
      stroke-width: 2;
      stroke-dasharray: none;
      opacity: 0.7;
    }
    .edge-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 9px;
      fill: var(--outline);
      text-anchor: middle;
    }
    .iteration-badge {
      font-family: 'Oswald', sans-serif;
      font-size: 18px;
      font-weight: 600;
      fill: var(--tertiary);
      text-anchor: middle;
      opacity: 0.8;
    }

    /* Feed Panel */
    .feed-panel {
      background: var(--surface-elevated);
      border: 1px solid var(--border-muted);
      border-radius: 4px;
      padding: 16px;
      max-height: 280px;
      display: flex;
      flex-direction: column;
    }
    .feed-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;
    }
    .event-count {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      color: var(--outline);
    }
    .feed-scroll {
      overflow-y: auto;
      flex: 1;
    }
    .feed-item {
      display: flex;
      gap: 12px;
      padding-bottom: 8px;
    }
    .feed-dot-col {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 0;
    }
    .feed-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .feed-dot.coach { background: var(--tertiary); }
    .feed-dot.simulate { background: var(--secondary); }
    .feed-dot.critic { background: var(--primary); }
    .feed-dot.report { background: var(--success-glow); }
    .feed-line {
      width: 2px;
      flex: 1;
      min-height: 16px;
      background: var(--outline-variant);
    }
    .feed-content {
      flex: 1;
      min-width: 0;
    }
    .feed-meta {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 2px;
    }
    .feed-node {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: var(--on-surface-variant);
    }
    .feed-time {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      color: var(--outline);
    }
    .feed-summary {
      font-family: 'Inter', sans-serif;
      font-size: 13px;
      color: var(--on-surface);
      margin: 0;
      line-height: 1.4;
    }

    /* Report Card */
    .report-card {
      background: var(--surface-elevated);
      border: 1px solid var(--success-glow);
      border-radius: 4px;
      overflow: hidden;
      animation: fadeSlideUp 0.4s ease-out;
    }
    .report-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 12px 16px;
      background: rgba(64, 145, 108, 0.08);
      border-bottom: 1px solid var(--success-glow);
    }
    .converged-badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 700;
      color: var(--success-glow);
      letter-spacing: 0.05em;
    }
    .report-body {
      padding: 20px;
    }
    .decision-hero {
      display: flex;
      align-items: baseline;
      gap: 12px;
      margin-bottom: 8px;
    }
    .decision-play {
      font-family: 'Oswald', sans-serif;
      font-size: 28px;
      font-weight: 600;
      color: var(--field-white);
      text-transform: uppercase;
    }
    .decision-formation {
      font-family: 'JetBrains Mono', monospace;
      font-size: 13px;
      color: var(--on-surface-variant);
    }
    .decision-rationale {
      font-family: 'Inter', sans-serif;
      font-size: 14px;
      color: var(--on-surface-variant);
      margin: 0 0 16px;
      line-height: 1.5;
    }
    .report-metrics {
      display: flex;
      gap: 24px;
      margin-bottom: 16px;
      padding: 12px;
      background: var(--surface-container-low);
      border-radius: 4px;
    }
    .rmetric {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .rm-label {
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--on-surface-variant);
    }
    .rm-value {
      font-family: 'JetBrains Mono', monospace;
      font-size: 16px;
      font-weight: 700;
      color: var(--field-white);
    }
    .rm-value.positive { color: var(--success-glow); }
    .rm-value.risk { color: var(--replay-red); }
    .critic-summary {
      padding-top: 12px;
      border-top: 1px solid var(--border-muted);
    }
    .critic-summary p {
      font-family: 'Inter', sans-serif;
      font-size: 13px;
      color: var(--on-surface);
      margin: 6px 0 0;
      line-height: 1.4;
    }

    /* Error */
    .error-card {
      background: var(--surface-elevated);
      border: 1px solid var(--replay-red);
      border-radius: 4px;
      padding: 16px;
    }
    .error-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 12px;
      color: var(--replay-red);
      margin: 8px 0 0;
    }

    /* Animations */
    @keyframes pulse-dot {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.4; }
    }
    @keyframes svg-pulse {
      0% { r: 48; opacity: 0.6; }
      100% { r: 64; opacity: 0; }
    }
    @keyframes edge-flow {
      0% { stroke-dashoffset: 20; }
      100% { stroke-dashoffset: 0; }
    }
    @keyframes fadeSlideUp {
      from { opacity: 0; transform: translateY(12px); }
      to { opacity: 1; transform: translateY(0); }
    }
  `]
})
export class RunViewerComponent implements OnInit, OnDestroy {
  runId = input.required<string>();

  status = signal<RunStatus>('running');
  events = signal<RunEvent[]>([]);
  finalReport = signal<Record<string, unknown> | null>(null);
  error = signal<string | null>(null);
  currentIteration = signal(0);
  activeNode = signal<string | null>('coach');
  lastTransition = signal<{ from: string; to: string } | null>(null);
  traversedEdges = signal<Set<string>>(new Set());
  revisionHappened = signal(false);

  private nodes: Record<string, NodeState> = {
    coach: { id: 'coach', label: 'COACH', icon: '', status: 'active', iterations: 0, lastSummary: '' },
    simulate: { id: 'simulate', label: 'SIMULATE', icon: '', status: 'idle', iterations: 0, lastSummary: '' },
    critic: { id: 'critic', label: 'CRITIC', icon: '', status: 'idle', iterations: 0, lastSummary: '' },
    report: { id: 'report', label: 'REPORT', icon: '', status: 'idle', iterations: 0, lastSummary: '' },
  };

  private sub?: Subscription;
  private pollInterval?: ReturnType<typeof setInterval>;
  private previousNode: string | null = null;

  constructor(private api: ApiService) {}

  ngOnInit() {
    this.sub = this.api.streamEvents(this.runId()).subscribe({
      next: (event) => {
        this.events.update(e => [...e, event]);
        this.processEvent(event);
      },
      complete: () => this.checkFinalState()
    });
    this.pollInterval = setInterval(() => this.checkFinalState(), 3000);
  }

  ngOnDestroy() {
    this.sub?.unsubscribe();
    if (this.pollInterval) clearInterval(this.pollInterval);
  }

  nodeState(id: string): NodeState {
    return this.nodes[id];
  }

  isEdgeActive(from: string, to: string): boolean {
    const t = this.lastTransition();
    return t?.from === from && t?.to === to;
  }

  isEdgeTraversed(from: string, to: string): boolean {
    return this.traversedEdges().has(`${from}->${to}`);
  }

  getSimulation(): Record<string, unknown> {
    return (this.finalReport()?.['simulation'] as Record<string, unknown>) || {};
  }

  hasSimulationData(): boolean {
    const sim = this.getSimulation();
    return sim['win_probability_delta'] != null || sim['success_rate'] != null;
  }

  formatWpa(val: unknown): string {
    if (typeof val === 'number') return (val > 0 ? '+' : '') + val.toFixed(4);
    return '—';
  }

  toPercent(val: unknown): string {
    if (typeof val === 'number') return (val * 100).toFixed(0) + '%';
    return '—';
  }

  private processEvent(event: RunEvent) {
    this.currentIteration.set(event.iteration);

    // Mark previous node as done
    if (this.previousNode && this.previousNode !== event.node) {
      this.nodes[this.previousNode].status = 'done';
      this.lastTransition.set({ from: this.previousNode, to: event.node });
      this.traversedEdges.update(edges => {
        const next = new Set(edges);
        next.add(`${this.previousNode}->${event.node}`);
        return next;
      });
    }

    // Track revision cycles (for potential future use)
    if (this.previousNode === 'critic' && event.node === 'coach') {
      this.revisionHappened.set(true);
    }

    // Update current node
    this.nodes[event.node].status = 'active';
    this.nodes[event.node].iterations++;
    this.nodes[event.node].lastSummary = event.summary;
    this.activeNode.set(event.node);
    this.previousNode = event.node;

    // If report node fires, mark it done after brief delay
    if (event.node === 'report') {
      setTimeout(() => {
        this.nodes['report'].status = 'done';
      }, 500);
    }
  }

  private checkFinalState() {
    this.api.getRun(this.runId()).subscribe({
      next: (state) => {
        if (state.final_report) {
          this.status.set('completed');
          try {
            this.finalReport.set(JSON.parse(state.final_report));
          } catch {
            this.finalReport.set({ raw: state.final_report });
          }
          // Mark all nodes done
          Object.values(this.nodes).forEach(n => { if (n.status !== 'idle') n.status = 'done'; });
          this.activeNode.set(null);
          this.lastTransition.set(null);
          if (this.pollInterval) clearInterval(this.pollInterval);
        } else if (state.failed) {
          this.status.set('failed');
          this.error.set(state.error_message);
          if (this.activeNode()) {
            this.nodes[this.activeNode()!].status = 'failed';
          }
          if (this.pollInterval) clearInterval(this.pollInterval);
        }
      },
      error: () => {}
    });
  }
}
