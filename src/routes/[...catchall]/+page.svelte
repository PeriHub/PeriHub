<!-- Catch-all 404, replaces pages/ErrorNotFound.vue -->
<script lang="ts">
  import Button from '$lib/components/ui/Button.svelte';
</script>

<svelte:head>
  <title>404 — PeriHub</title>
</svelte:head>

<div class="flex min-h-[70vh] flex-col items-center justify-center gap-4 px-6 text-center">
  <div class="font-display text-muted-foreground text-8xl leading-none tabular-nums">404</div>
  <p class="text-lg">This page doesn't exist</p>
  <Button href="/" class="mt-4">Back to home</Button>
</div>
