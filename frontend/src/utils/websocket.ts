import type { ChatMessage } from '../types';

type WsEventType = 'messageAccepted' | 'messageReceived' | 'error' | 'open' | 'close';
type MessageCallback = (data: any, requestId?: string) => void;

function createRequestId(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();

  // 热点的 HTTP 页面也能使用 getRandomValues 生成 UUID v4。
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-');
}

export class ChatWebSocket {
  private ws: WebSocket | null = null;
  private url: string;
  private reconnectCount = 0;
  private maxReconnect = 3;
  private reconnectTimer: number | null = null;
  private listeners: Map<WsEventType, Set<MessageCallback>> = new Map();
  private pendingMessages: Map<string, { receiverId: number; content: string }> = new Map();

  constructor(url = '/ws/chat') {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    this.url = url.startsWith('http') ? url.replace(/^http/, 'ws') : `${protocol}//${window.location.host}${url}`;
  }

  // 注册事件监听
  on(event: WsEventType, callback: MessageCallback) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, new Set());
    }
    this.listeners.get(event)!.add(callback);
    return () => this.off(event, callback);
  }

  // 移除事件监听
  off(event: WsEventType, callback: MessageCallback) {
    this.listeners.get(event)?.delete(callback);
  }

  private emit(event: WsEventType, data: any, requestId?: string) {
    this.listeners.get(event)?.forEach(cb => cb(data, requestId));
  }

  // 建立连接
  connect() {
    if (this.ws?.readyState === WebSocket.OPEN || this.ws?.readyState === WebSocket.CONNECTING) return;

    this.ws = new WebSocket(this.url);

    this.ws.onopen = () => {
      this.reconnectCount = 0;
      this.emit('open', null);
    };

    this.ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        const requestId = msg.requestId;

        switch (msg.type) {
          case 'messageAccepted':
            this.pendingMessages.delete(requestId);
            this.emit('messageAccepted', msg.payload, requestId);
            break;
          case 'messageReceived':
            this.emit('messageReceived', msg.payload as ChatMessage, requestId);
            break;
          case 'error':
            this.pendingMessages.delete(requestId);
            this.emit('error', msg.payload, requestId);
            break;
        }
      } catch {
        // 忽略非JSON消息
      }
    };

    this.ws.onclose = (event) => {
      this.emit('close', event);
      // 4401是认证失败，不重连
      if (event.code !== 4401 && this.reconnectCount < this.maxReconnect) {
        this.scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  private scheduleReconnect() {
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer);
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectCount++;
      this.connect();
    }, 3000);
  }

  // 发送私聊消息，返回requestId
  sendPrivateMessage(receiverId: number, content: string): string {
    const requestId = createRequestId();
    const data = {
      type: 'privateMessage',
      requestId,
      payload: {
        receiverId,
        content,
      },
    };

    this.pendingMessages.set(requestId, { receiverId, content });

    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    } else {
      this.connect();
      this.ws?.addEventListener('open', () => {
        this.ws?.send(JSON.stringify(data));
      }, { once: true });
    }

    return requestId;
  }

  // 主动断开
  disconnect() {
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer);
    this.reconnectCount = this.maxReconnect;
    this.pendingMessages.clear();
    this.ws?.close();
    this.ws = null;
  }

  get connected() {
    return this.ws?.readyState === WebSocket.OPEN;
  }
}

export const chatWs = new ChatWebSocket();
