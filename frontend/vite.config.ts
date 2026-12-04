import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { connect, isIPv4 } from 'node:net';
import { networkInterfaces } from 'node:os';
import { TLSSocket } from 'node:tls';
import type { ClientRequest, IncomingMessage } from 'node:http';
import { defineConfig, type Plugin, type UserConfig, type ProxyOptions } from 'vite';
import vue from '@vitejs/plugin-vue';

const backend = `http://127.0.0.1:${Number(process.env.CHAT_BACKEND_PORT || 8000)}`;
const certHeader = 'x-chat-client-serial';

function portIsListening(host: string, port: number): Promise<boolean> {
  return new Promise(resolve => {
    const socket = connect({ host, port });
    const finish = (open: boolean) => {
      socket.destroy();
      resolve(open);
    };
    socket.once('connect', () => finish(true));
    socket.once('error', () => finish(false));
    socket.setTimeout(800, () => finish(false));
  });
}

const wifiUrls: Plugin = {
  name: 'wifi-entry-urls',
  configureServer(server) {
    const printLocal = server.printUrls.bind(server);
    server.printUrls = () => {
      printLocal();
      const log = (message: string) => server.config.logger.info('  ➜  ' + message);
      let host: string;
      try {
        const entry = JSON.parse(readFileSync(join(server.config.publicDir, 'chat-entry.json'), 'utf8'));
        host = new URL(entry.url).hostname;
      } catch {
        log('Wi-Fi 入口尚未配置，请在 backend 目录运行 python -m app.start_chat <WLAN IPv4>');
        return;
      }
      const local = isIPv4(host) && Object.values(networkInterfaces()).flat().some(ip => ip?.address === host);
      const entries = [
        { label: 'Wi-Fi 注册领证', port: 8444, path: '/register' },
        { label: 'Wi-Fi 持证聊天', port: 8443, path: '/chat' },
      ];
      void Promise.all(entries.map(async ({ label, port, path }) => {
        const open = local && await portIsListening(host, port);
        return label + ': https://' + host + ':' + port + path + (open ? '' : ' （未监听，请检查 WLAN 地址和服务）');
      })).then(lines => lines.forEach(log));
    };
  },
};

const enrollmentProxy: ProxyOptions = {
  target: backend,
  changeOrigin: true,
  configure(proxy) {
    proxy.on('proxyReq', req => req.removeHeader(certHeader));
    proxy.on('proxyRes', response => {
      const cookies = response.headers['set-cookie'];
      if (cookies) response.headers['set-cookie'] = cookies.map(cookie =>
        /;\s*secure(?:;|$)/i.test(cookie) ? cookie : cookie + '; Secure');
    });
  },
};

function setIdentity(outgoing: ClientRequest, incoming: IncomingMessage) {
  const socket = incoming.socket;
  if (socket instanceof TLSSocket && socket.authorized) {
    outgoing.setHeader(certHeader, socket.getPeerCertificate().serialNumber.toLowerCase());
  } else {
    outgoing.destroy(new Error('Client certificate required'));
  }
}

const secureProxy: ProxyOptions = {
  target: backend,
  changeOrigin: true,
  configure(proxy) {
    proxy.on('proxyReq', setIdentity);
    proxy.on('proxyReqWs', setIdentity);
  },
};

export default defineConfig(({ mode }): UserConfig => {
  const secure = mode === 'mtls';
  const enroll = mode === 'enroll';
  const directory = process.env.CHAT_TLS_DIR;
  if ((secure || enroll) && !directory) throw new Error('Start the listeners with python -m app.start_chat');
  return {
    plugins: [vue(), wifiUrls],
    server: {
      host: '127.0.0.1', port: 5173, strictPort: true,
      proxy: { '^/api/(auth|cert|recovery/(?:mine$|apply$|claim/[0-9]+$))/?': { target: backend, changeOrigin: true,
        configure(proxy) { proxy.on('proxyReq', req => req.removeHeader(certHeader)); },
      } },
    },
    preview: secure || enroll ? {
      port: secure ? 8443 : 8444, strictPort: true,
      https: {
        key: readFileSync(join(directory!, 'server.key')),
        cert: readFileSync(join(directory!, 'server.pem')),
        ca: readFileSync(join(directory!, 'root.pem')),
        requestCert: secure, rejectUnauthorized: secure,
        ALPNProtocols: ['http/1.1'],
      },
      proxy: enroll ? {
        '^/api/auth/(register|login|me|logout)$': enrollmentProxy,
        '^/api/recovery/(mine|apply|claim/[0-9]+)$': enrollmentProxy,
        '^/api/cert/(status|download/(client|root))$': enrollmentProxy,
      } : {
        '^/api/auth/(login|me|logout)$': secureProxy,
        '^/api/recovery/(queue|users|review/[0-9]+)(\\?|$)': secureProxy,
        '^/api/cert/(status|download/(client|root))$': secureProxy,
        '^/api/(users(/online)?|messages/private/[0-9]+)(\\?|$)': secureProxy,
        '^/api/social/(posts|profile|requests|search|request/[0-9]+|respond/[0-9]+)(\\?|$)': secureProxy,
        '/ws/chat': { ...secureProxy, ws: true },
      },
    } : { host: '127.0.0.1', proxy: {} },
  };
});
