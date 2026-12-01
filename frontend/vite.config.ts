import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      // HTTPS接口代理
      '/api': {
        target: 'https://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
      // WSS加密WebSocket代理
      '/ws/chat': {
        target: 'wss://localhost:8000',
        ws: true,
        secure: false,
      },
    },
  },
});
