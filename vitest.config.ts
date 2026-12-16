import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [sveltekit()], // $lib and runes (stores)
  test: {
    environment: 'node',
    include: ['test/unit/**/*.{test,spec}.ts']
  }
});
