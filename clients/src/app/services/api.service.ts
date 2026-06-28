import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { GameSituation, QuickEvalResponse, RunState, RunEvent } from '../models/api.models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly baseUrl = 'http://localhost:8000';

  constructor(private http: HttpClient) {}

  quickEval(situation: GameSituation): Observable<QuickEvalResponse> {
    return this.http.post<QuickEvalResponse>(`${this.baseUrl}/quick-eval`, situation);
  }

  startRun(situation: GameSituation): Observable<{ run_id: string }> {
    return this.http.post<{ run_id: string }>(`${this.baseUrl}/runs`, situation);
  }

  getRun(runId: string): Observable<RunState> {
    return this.http.get<RunState>(`${this.baseUrl}/runs/${runId}`);
  }

  listRuns(): Observable<{ runs: Array<{ run_id: string; timestamp: string }> }> {
    return this.http.get<{ runs: Array<{ run_id: string; timestamp: string }> }>(`${this.baseUrl}/runs`);
  }

  getReplay(runId: string): Observable<{ run_id: string; checkpoints: unknown[] }> {
    return this.http.get<{ run_id: string; checkpoints: unknown[] }>(`${this.baseUrl}/runs/${runId}/replay`);
  }

  streamEvents(runId: string): Observable<RunEvent> {
    return new Observable<RunEvent>((subscriber) => {
      const eventSource = new EventSource(`${this.baseUrl}/runs/${runId}/events`);

      eventSource.onmessage = (event) => {
        try {
          subscriber.next(JSON.parse(event.data));
        } catch {
          // skip malformed events
        }
      };

      eventSource.onerror = () => {
        eventSource.close();
        subscriber.complete();
      };

      return () => eventSource.close();
    });
  }

  healthCheck(): Observable<{ status: string; version: string }> {
    return this.http.get<{ status: string; version: string }>(`${this.baseUrl}/health`);
  }
}
