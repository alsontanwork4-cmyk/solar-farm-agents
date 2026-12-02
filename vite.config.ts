import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  root: 'frontend',
  plugins: [react()],
  server: {
    proxy: {
      '/api': process.env.SOLAR_API_TARGET ?? 'http://127.0.0.1:8000',
    },
  },
});
