import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { ApiService } from '../api/api.service';

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private api = inject(ApiService);

  getResumen(): Observable<any> {
    return this.api.get('/api/v1/analytics/resumen');
  }

  getTiempoAsignacion(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/tiempo-asignacion');
  }

  getTiempoLlegada(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/tiempo-llegada');
  }

  getIncidentesPorTipo(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/incidentes-por-tipo');
  }

  getTalleresEficientes(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/talleres-eficientes');
  }

  getZonasCalor(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/zonas-calor');
  }

  getCancelados(): Observable<any[]> {
    return this.api.get('/api/v1/analytics/cancelados');
  }

  getSLA(slaMinutos: number = 30): Observable<any> {
    return this.api.get(`/api/v1/analytics/sla?sla_minutos=${slaMinutos}`);
  }
}
