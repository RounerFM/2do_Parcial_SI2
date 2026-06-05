import { Injectable, inject, OnDestroy } from '@angular/core';
import { Subject, Observable, filter, map } from 'rxjs';
import { ConfigService } from '../config/config.service';

export interface WsMessage {
  event?: string;
  data?: any;
  type?: string;
  table?: string;
  id?: number;
  idEmergencia?: number;
  rol_remitente?: string;
}

@Injectable({ providedIn: 'root' })
export class SocketService implements OnDestroy {
  private socket: WebSocket | null = null;
  private messageSubject = new Subject<WsMessage>();
  private retryCount = 0;
  private readonly MAX_RETRIES = 10;
  private readonly BASE_DELAY_MS = 1000;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private currentChannel: string | null = null;
  private token: string | null = null;
  private configService = inject(ConfigService);

  // ─── Conexión por tipo de canal ──────────────────────────────────

  connectToIncident(tenantId: number, incidentId: number, token: string): void {
    const path = `/ws/incidente/${tenantId}/${incidentId}`;
    this._connect(path, token);
  }

  connectToTenant(tenantId: number, token: string): void {
    const path = `/ws/tenant/${tenantId}`;
    this._connect(path, token);
  }

  connectToUser(tenantId: number, userId: number, token: string): void {
    const path = `/ws/user/${tenantId}/${userId}`;
    this._connect(path, token);
  }

  /** Conexión legada por client_id (compatibilidad) */
  connect(clientId: string): void {
    this._connect(`/ws/${clientId}`, null);
  }

  // ─── Conexión interna ────────────────────────────────────────────

  private _connect(path: string, token: string | null): void {
    this._clearRetryTimer();

    if (
      this.socket &&
      (this.socket.readyState === WebSocket.OPEN ||
        this.socket.readyState === WebSocket.CONNECTING) &&
      this.currentChannel === path
    ) {
      return;
    }

    this._closeSocket();
    this.currentChannel = path;
    this.token = token;

    const baseWs = this.configService.apiUrl.replace(/^http/, 'ws');
    const queryToken = token ? `?token=${encodeURIComponent(token)}` : '';
    const wsUrl = `${baseWs}${path}${queryToken}`;

    console.log(`[WS] Connecting → ${path} (retry ${this.retryCount})`);
    this.socket = new WebSocket(wsUrl);

    this.socket.onopen = () => {
      console.log('[WS] Connected ✅', path);
      this.retryCount = 0;
      this._startHeartbeat();
    };

    this.socket.onmessage = (event) => {
      try {
        const msg: WsMessage = JSON.parse(event.data);
        if (msg.event === 'pong') return;
        this.messageSubject.next(msg);
      } catch (e) {
        console.error('[WS] Parse error:', e);
      }
    };

    this.socket.onclose = (event) => {
      this._stopHeartbeat();
      if (event.code === 4001 || event.code === 4003) {
        console.error('[WS] Auth/access denied, not reconnecting');
        return;
      }
      if (this.currentChannel) {
        this._scheduleReconnect();
      }
    };

    this.socket.onerror = () => {
      // onclose fires after onerror, reconnect happens there
    };
  }

  // ─── Reconexión con backoff exponencial ─────────────────────────

  private _scheduleReconnect(): void {
    if (this.retryCount >= this.MAX_RETRIES) {
      console.error('[WS] Max retries reached');
      return;
    }
    this.retryCount++;
    const delay = Math.min(this.BASE_DELAY_MS * Math.pow(2, this.retryCount), 30_000);
    console.log(`[WS] Reconnecting in ${delay}ms (attempt ${this.retryCount}/${this.MAX_RETRIES})`);
    this.retryTimer = setTimeout(() => {
      if (this.currentChannel) {
        this._connect(this.currentChannel, this.token);
      }
    }, delay);
  }

  // ─── Heartbeat ───────────────────────────────────────────────────

  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;

  private _startHeartbeat(): void {
    this.heartbeatTimer = setInterval(() => {
      this.send({ event: 'ping' });
    }, 25_000);
  }

  private _stopHeartbeat(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  // ─── Enviar ──────────────────────────────────────────────────────

  send(message: WsMessage): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    }
  }

  sendGpsUpdate(lat: number, lng: number): void {
    this.send({ event: 'gps_update', data: { lat, lng } });
  }

  sendChatMessage(content: string, remitente_id: number, rol: string): void {
    this.send({ event: 'nuevo_mensaje', data: { content, remitente_id, rol } });
  }

  // ─── Observables filtrados ───────────────────────────────────────

  getMessages(): Observable<WsMessage> {
    return this.messageSubject.asObservable();
  }

  on(event: string): Observable<any> {
    return this.messageSubject.asObservable().pipe(
      filter((m) => m.event === event),
      map((m) => m.data)
    );
  }

  // ─── Desconectar ─────────────────────────────────────────────────

  disconnect(): void {
    this.currentChannel = null;
    this.retryCount = 0;
    this._clearRetryTimer();
    this._stopHeartbeat();
    this._closeSocket();
    console.log('[WS] Disconnected');
  }

  private _closeSocket(): void {
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.onerror = null;
      this.socket.close();
      this.socket = null;
    }
  }

  private _clearRetryTimer(): void {
    if (this.retryTimer) {
      clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
  }

  ngOnDestroy(): void {
    this.disconnect();
  }
}
