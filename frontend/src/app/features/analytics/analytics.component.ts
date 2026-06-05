import { Component, OnInit, inject, AfterViewInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { BaseChartDirective } from 'ng2-charts';
import { ChartConfiguration, ChartOptions, ChartType } from 'chart.js';
import { LucideAngularModule, BarChart2, Clock, MapPin, Truck, XCircle, CheckCircle, Award } from 'lucide-angular';
import { AnalyticsService } from '../../core/services/analytics.service';
import { forkJoin } from 'rxjs';

@Component({
  selector: 'app-analytics',
  standalone: true,
  imports: [CommonModule, FormsModule, BaseChartDirective, LucideAngularModule],
  template: `
    <div class="p-6 min-h-screen bg-[#050505] text-white">
      <!-- Header -->
      <div class="flex items-end justify-between mb-8 border-b border-zinc-900 pb-6">
        <div>
          <div class="flex items-center gap-2 mb-1">
            <div class="w-2 h-2 bg-primary"></div>
            <span class="text-[10px] font-bold uppercase tracking-[.4em] text-zinc-500">KPI Dashboard v1.0</span>
          </div>
          <h1 class="text-3xl font-bold uppercase tracking-tight">Analítica <span class="text-zinc-600 font-normal">Operacional</span></h1>
        </div>
        <button (click)="loadAll()" class="px-4 py-2 bg-zinc-900 border border-zinc-800 text-xs font-bold uppercase tracking-widest hover:border-primary transition-colors">
          ↻ Actualizar
        </button>
      </div>

      <!-- Resumen KPIs -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6" *ngIf="resumen">
        <div class="card-industrial p-5">
          <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500 mb-1">Total Incidentes</div>
          <div class="text-3xl font-black">{{ resumen.total_incidentes || 0 }}</div>
        </div>
        <div class="card-industrial p-5">
          <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500 mb-1">Finalizados</div>
          <div class="text-3xl font-black text-emerald-500">{{ resumen.finalizados || 0 }}</div>
          <div class="text-[9px] text-zinc-600 mt-1">{{ resumen.tasa_finalizacion_pct || 0 }}% tasa</div>
        </div>
        <div class="card-industrial p-5">
          <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500 mb-1">Cancelados</div>
          <div class="text-3xl font-black text-red-500">{{ resumen.cancelados || 0 }}</div>
        </div>
        <div class="card-industrial p-5">
          <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500 mb-1">Activos</div>
          <div class="text-3xl font-black text-amber-500">{{ resumen.activos || 0 }}</div>
        </div>
      </div>

      <!-- Tiempos promedio -->
      <div class="grid grid-cols-2 gap-3 mb-6" *ngIf="resumen">
        <div class="card-industrial p-5 flex items-center gap-4">
          <lucide-icon [name]="Clock" class="w-8 h-8 text-zinc-600"></lucide-icon>
          <div>
            <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500">Tiempo prom. asignación</div>
            <div class="text-2xl font-black">{{ resumen.avg_min_asignacion ?? '—' }} <span class="text-xs text-zinc-500 font-normal">min</span></div>
          </div>
        </div>
        <div class="card-industrial p-5 flex items-center gap-4">
          <lucide-icon [name]="Truck" class="w-8 h-8 text-zinc-600"></lucide-icon>
          <div>
            <div class="text-[9px] font-bold uppercase tracking-widest text-zinc-500">Tiempo prom. llegada</div>
            <div class="text-2xl font-black">{{ resumen.avg_min_llegada ?? '—' }} <span class="text-xs text-zinc-500 font-normal">min</span></div>
          </div>
        </div>
      </div>

      <!-- Charts row -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        <!-- Incidentes por tipo -->
        <div class="card-industrial p-6">
          <h3 class="text-xs font-bold uppercase tracking-widest text-zinc-400 mb-4">Incidentes por Tipo</h3>
          <div class="h-64" *ngIf="pieChartData.datasets[0].data.length > 0">
            <canvas baseChart [data]="pieChartData" [options]="pieChartOptions" [type]="pieChartType"></canvas>
          </div>
          <div *ngIf="pieChartData.datasets[0].data.length === 0" class="h-64 flex items-center justify-center text-zinc-600 text-xs uppercase tracking-widest">Sin datos</div>
        </div>

        <!-- Tiempo de asignación por día -->
        <div class="card-industrial p-6">
          <h3 class="text-xs font-bold uppercase tracking-widest text-zinc-400 mb-4">Tiempo Asignación (últimos 30 días)</h3>
          <div class="h-64" *ngIf="barChartData.datasets[0].data.length > 0">
            <canvas baseChart [data]="barChartData" [options]="barChartOptions" [type]="barChartType"></canvas>
          </div>
          <div *ngIf="barChartData.datasets[0].data.length === 0" class="h-64 flex items-center justify-center text-zinc-600 text-xs uppercase tracking-widest">Sin datos</div>
        </div>
      </div>

      <!-- SLA -->
      <div class="card-industrial p-6 mb-6" *ngIf="sla">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-xs font-bold uppercase tracking-widest text-zinc-400">Cumplimiento SLA (objetivo: {{ sla.sla_objetivo_min }} min)</h3>
          <div class="flex items-center gap-2">
            <input type="number" [(ngModel)]="slaMinutos" (change)="loadSLA()" min="5" max="120"
              class="w-16 bg-zinc-900 border border-zinc-800 text-xs text-center px-2 py-1 text-white">
            <span class="text-xs text-zinc-500">min</span>
          </div>
        </div>
        <div class="flex items-center gap-6">
          <div class="text-5xl font-black" [class.text-emerald-500]="(sla.cumplimiento_pct || 0) >= 80" [class.text-amber-500]="(sla.cumplimiento_pct || 0) >= 50 && (sla.cumplimiento_pct || 0) < 80" [class.text-red-500]="(sla.cumplimiento_pct || 0) < 50">
            {{ sla.cumplimiento_pct ?? 0 }}%
          </div>
          <div class="flex-1">
            <div class="h-3 bg-zinc-900 rounded-full overflow-hidden">
              <div class="h-full rounded-full transition-all"
                [style.width.%]="sla.cumplimiento_pct || 0"
                [class.bg-emerald-500]="(sla.cumplimiento_pct || 0) >= 80"
                [class.bg-amber-500]="(sla.cumplimiento_pct || 0) >= 50 && (sla.cumplimiento_pct || 0) < 80"
                [class.bg-red-500]="(sla.cumplimiento_pct || 0) < 50">
              </div>
            </div>
            <div class="flex justify-between text-[9px] text-zinc-500 mt-2 uppercase tracking-widest">
              <span>Dentro SLA: {{ sla.dentro_sla }}</span>
              <span>Fuera SLA: {{ sla.fuera_sla }}</span>
              <span>Total: {{ sla.total_medidos }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Talleres eficientes -->
      <div class="card-industrial p-6 mb-6" *ngIf="talleres.length">
        <h3 class="text-xs font-bold uppercase tracking-widest text-zinc-400 mb-4">
          <lucide-icon [name]="Award" class="w-4 h-4 inline mr-2 text-amber-500"></lucide-icon>
          Talleres más eficientes
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead>
              <tr class="text-zinc-500 uppercase tracking-widest border-b border-zinc-800">
                <th class="text-left py-2">Taller</th>
                <th class="text-right py-2">Emergencias</th>
                <th class="text-right py-2">Prom. respuesta</th>
                <th class="text-right py-2">Prom. atención</th>
              </tr>
            </thead>
            <tbody>
              <tr *ngFor="let t of talleres; let i = index" class="border-b border-zinc-900 hover:bg-zinc-900/30">
                <td class="py-2 font-medium">
                  <span class="text-zinc-600 mr-2">#{{i+1}}</span>
                  {{ t.nombre }}
                </td>
                <td class="text-right text-zinc-400">{{ t.total_emergencias }}</td>
                <td class="text-right" [class.text-emerald-500]="t.avg_min_respuesta < 15">
                  {{ t.avg_min_respuesta ?? '—' }} min
                </td>
                <td class="text-right text-zinc-400">{{ t.avg_min_atencion ?? '—' }} min</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Zonas de calor (mapa) -->
      <div class="card-industrial p-6" *ngIf="zonas.length">
        <h3 class="text-xs font-bold uppercase tracking-widest text-zinc-400 mb-4">
          <lucide-icon [name]="MapPin" class="w-4 h-4 inline mr-2 text-red-500"></lucide-icon>
          Zonas con más incidentes
        </h3>
        <div id="kpi-map" class="h-96 rounded bg-zinc-900"></div>
      </div>

      <!-- Estado cargando -->
      <div *ngIf="loading" class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
        <div class="text-xs font-bold uppercase tracking-widest text-zinc-400 animate-pulse">Cargando KPIs...</div>
      </div>
    </div>
  `,
  styles: [`:host { display: block; }`]
})
export class AnalyticsComponent implements OnInit, AfterViewInit, OnDestroy {
  private analyticsService = inject(AnalyticsService);

  readonly BarChart2 = BarChart2;
  readonly Clock = Clock;
  readonly MapPin = MapPin;
  readonly Truck = Truck;
  readonly XCircle = XCircle;
  readonly CheckCircle = CheckCircle;
  readonly Award = Award;

  loading = false;
  resumen: any = null;
  sla: any = null;
  talleres: any[] = [];
  zonas: any[] = [];
  slaMinutos = 30;

  private mapInstance: any = null;

  // ─── Chart: pie incidentes por tipo ─────────────────────────────
  pieChartData: ChartConfiguration['data'] = {
    datasets: [{ data: [], backgroundColor: ['#FF5733','#3B82F6','#10B981','#F59E0B','#8B5CF6','#EC4899'] }],
    labels: []
  };
  pieChartOptions: ChartOptions = {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { position: 'bottom', labels: { color: '#71717a', font: { size: 10 } } } }
  };
  pieChartType: ChartType = 'doughnut';

  // ─── Chart: bar tiempo asignacion ────────────────────────────────
  barChartData: ChartConfiguration['data'] = {
    datasets: [{ data: [], label: 'Minutos', backgroundColor: 'rgba(255,87,51,0.6)', borderColor: '#FF5733', borderWidth: 1 }],
    labels: []
  };
  barChartOptions: ChartOptions = {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { display: false } },
    scales: {
      y: { beginAtZero: true, grid: { color: '#18181b' }, ticks: { color: '#52525b', font: { size: 9 } } },
      x: { grid: { display: false }, ticks: { color: '#52525b', font: { size: 9 } } }
    }
  };
  barChartType: ChartType = 'bar';

  ngOnInit(): void {
    this.loadAll();
  }

  ngAfterViewInit(): void {
    // El mapa se inicializa después de que los datos carguen
  }

  loadAll(): void {
    this.loading = true;
    forkJoin({
      resumen: this.analyticsService.getResumen(),
      tipos: this.analyticsService.getIncidentesPorTipo(),
      tiempoAsig: this.analyticsService.getTiempoAsignacion(),
      talleres: this.analyticsService.getTalleresEficientes(),
      zonas: this.analyticsService.getZonasCalor(),
      sla: this.analyticsService.getSLA(this.slaMinutos),
    }).subscribe({
      next: (data) => {
        this.resumen = data.resumen;
        this.sla = data.sla;
        this.talleres = data.talleres;
        this.zonas = data.zonas;
        this._updatePieChart(data.tipos);
        this._updateBarChart(data.tiempoAsig);
        this.loading = false;
        setTimeout(() => this._initMap(), 100);
      },
      error: () => { this.loading = false; }
    });
  }

  loadSLA(): void {
    this.analyticsService.getSLA(this.slaMinutos).subscribe(data => this.sla = data);
  }

  private _updatePieChart(tipos: any[]): void {
    this.pieChartData.labels = tipos.map((t: any) => t.categoria);
    this.pieChartData.datasets[0].data = tipos.map((t: any) => t.total);
  }

  private _updateBarChart(tiempos: any[]): void {
    const reversed = [...tiempos].reverse();
    this.barChartData.labels = reversed.map((t: any) => t.dia?.slice(5)); // MM-DD
    this.barChartData.datasets[0].data = reversed.map((t: any) => t.avg_min ?? 0);
  }

  private _initMap(): void {
    if (!this.zonas.length) return;
    const mapEl = document.getElementById('kpi-map');
    if (!mapEl) return;

    import('leaflet').then((L) => {
      if (this.mapInstance) {
        this.mapInstance.remove();
      }
      const center = this.zonas[0];
      this.mapInstance = (L as any).map('kpi-map').setView([center.latitud, center.longitud], 12);
      (L as any).tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap'
      }).addTo(this.mapInstance);

      // Agrupar por coordenada y contar
      const counts = new Map<string, number>();
      this.zonas.forEach(z => {
        const key = `${z.latitud},${z.longitud}`;
        counts.set(key, (counts.get(key) || 0) + 1);
      });

      counts.forEach((count, key) => {
        const [lat, lng] = key.split(',').map(Number);
        const radius = Math.min(8 + count * 3, 40);
        (L as any).circleMarker([lat, lng], {
          radius,
          fillColor: count > 5 ? '#FF5733' : count > 2 ? '#F59E0B' : '#3B82F6',
          color: '#fff',
          weight: 1,
          fillOpacity: 0.7,
        }).bindPopup(`${count} incidente(s)`).addTo(this.mapInstance);
      });
    });
  }

  ngOnDestroy(): void {
    if (this.mapInstance) {
      this.mapInstance.remove();
      this.mapInstance = null;
    }
  }
}
