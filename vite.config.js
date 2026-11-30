import { defineConfig } from 'vite';

const localServer = { host: '127.0.0.1', port: 5000, strictPort: true };

export default defineConfig({
  base: './',
  esbuild: { jsx: 'automatic' },
  server: localServer,
  preview: localServer,
});
