/**
 * Módulo 5 — Offline Queue para Angular PWA
 * Guarda operaciones pendientes en IndexedDB cuando no hay red.
 * Las sincroniza automáticamente al recuperar conexión.
 */
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, fromEvent, merge, of } from 'rxjs';
import { map, distinctUntilChanged, switchMap } from 'rxjs/operators';
import { ConfigService } from '../config/config.service';

export interface PendingOperation {
  id: string;
  url: string;
  method: 'POST' | 'PUT' | 'PATCH';
  body: any;
  headers?: Record<string, string>;
  createdAt: number;
  retries: number;
  status: 'pending' | 'synced' | 'error';
}

const DB_NAME = 'piaev_offline';
const STORE_NAME = 'pending_ops';
const DB_VERSION = 1;

@Injectable({ providedIn: 'root' })
export class OfflineQueueService {
  private http = inject(HttpClient);
  private config = inject(ConfigService);

  private _pendingCount$ = new BehaviorSubject<number>(0);
  readonly pendingCount$ = this._pendingCount$.asObservable();

  private _isOnline$ = merge(
    of(navigator.onLine),
    fromEvent(window, 'online').pipe(map(() => true)),
    fromEvent(window, 'offline').pipe(map(() => false)),
  ).pipe(distinctUntilChanged());

  private db: IDBDatabase | null = null;

  constructor() {
    this._openDb().then(() => {
      this._refreshCount();
      // Sincronizar al volver online
      this._isOnline$.subscribe((online) => {
        if (online) this.syncAll();
      });
    });
  }

  // ─── IndexedDB ────────────────────────────────────────────────

  private _openDb(): Promise<void> {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = (e: any) => {
        const db = e.target.result as IDBDatabase;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          const store = db.createObjectStore(STORE_NAME, { keyPath: 'id' });
          store.createIndex('status', 'status');
        }
      };
      req.onsuccess = (e: any) => {
        this.db = e.target.result as IDBDatabase;
        resolve();
      };
      req.onerror = () => reject(req.error);
    });
  }

  // ─── Encolar operación ────────────────────────────────────────

  async enqueue(
    url: string,
    method: PendingOperation['method'],
    body: any,
    headers?: Record<string, string>,
  ): Promise<string> {
    const op: PendingOperation = {
      id: this._uuid(),
      url,
      method,
      body,
      headers,
      createdAt: Date.now(),
      retries: 0,
      status: 'pending',
    };
    await this._put(op);
    await this._refreshCount();
    // Intentar sync inmediato si hay conexión
    if (navigator.onLine) this.syncAll();
    return op.id;
  }

  // ─── Sincronizar todos los pendientes ────────────────────────

  async syncAll(): Promise<void> {
    if (!this.db) return;
    const pending = await this._getByStatus('pending');
    for (const op of pending) {
      await this._syncOne(op);
    }
    await this._refreshCount();
  }

  private async _syncOne(op: PendingOperation): Promise<void> {
    try {
      const fullUrl = op.url.startsWith('http') ? op.url : `${this.config.apiUrl}${op.url}`;
      await this.http.request(op.method, fullUrl, { body: op.body }).toPromise();
      op.status = 'synced';
      await this._put(op);
    } catch (e) {
      op.retries++;
      if (op.retries >= 5) op.status = 'error';
      await this._put(op);
    }
  }

  // ─── IndexedDB helpers ────────────────────────────────────────

  private _put(op: PendingOperation): Promise<void> {
    return new Promise((resolve, reject) => {
      const tx = this.db!.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).put(op).onsuccess = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  private _getByStatus(status: string): Promise<PendingOperation[]> {
    return new Promise((resolve, reject) => {
      const tx = this.db!.transaction(STORE_NAME, 'readonly');
      const store = tx.objectStore(STORE_NAME);
      const index = store.index('status');
      const req = index.getAll(status);
      req.onsuccess = () => resolve(req.result as PendingOperation[]);
      req.onerror = () => reject(req.error);
    });
  }

  private async _refreshCount(): Promise<void> {
    const pending = await this._getByStatus('pending');
    this._pendingCount$.next(pending.length);
  }

  private _uuid(): string {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
    });
  }

  get isOnline$() {
    return this._isOnline$;
  }
}
