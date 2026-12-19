<!-- Toolpath preview of an uploaded G-code mesh, after
     https://github.com/xyz-tools/gcode-preview-svelte. Loaded with a dynamic
     import() by ModelView, since gcode-preview brings its own three.js copy. -->
<script lang="ts">
  import { GCodePreview } from 'gcode-preview';
  import { api } from '$lib/api/client';
  import { viewStore } from '$lib/stores/view-store.svelte';

  let {
    modelName,
    folderName,
    filename
  }: { modelName: string; folderName: string; filename: string } = $props();

  let canvas: HTMLCanvasElement;
  let preview: GCodePreview | undefined;
  // Identifies the most recent load, so a request that resolves late can bail out.
  let loadId = 0;
  let loading = $state(false);
  let error = $state('');

  // No reactive reads: set the preview up once, tear it down on unmount.
  $effect(() => {
    // gcode-preview's renderer has no antialias option, and its 1 px lines step without it. three.js gets the
    // canvas' context through getContext, which returns this one, created first with antialiasing.
    canvas.getContext('webgl2', { antialias: true });
    preview = new GCodePreview({ canvas, extrusionColor: 'hotpink' });
    const observer = new ResizeObserver(() => preview?.sceneManager.resize());
    observer.observe(canvas);
    return () => {
      observer.disconnect();
      loadId++;
      preview?.dispose();
      preview = undefined;
    };
  });

  // The same background as the other 3D views (it follows dark mode).
  $effect(() => {
    const color = viewStore.sceneBackground;
    if (!preview) return;
    preview.sceneManager.backgroundColor = color;
    preview.sceneManager.render();
  });

  $effect(() => {
    load(
      `/workspaces/${encodeURIComponent(modelName)}/${encodeURIComponent(folderName)}/files/${encodeURIComponent(filename)}`
    );
  });

  // The default camera frames a whole 200 mm print bed, so small parts are a speck.
  // Aim at the part instead, keeping the default viewing direction.
  function fitCamera(p: GCodePreview) {
    const { center, size } = p.job.boundingBox;
    if (!center || !size) return;
    const { camera, controls } = p.sceneManager;
    // G-code (x, y, z) is drawn rotated to scene (x, z, -y).
    const target = controls.target.set(center.x, center.z, -center.y);
    const radius = Math.max(Math.hypot(size.x, size.y, size.z) / 2, 1);
    const fov = 'fov' in camera ? (camera.fov * Math.PI) / 180 : Math.PI / 4;
    const direction = camera.position.clone().sub(target).normalize();
    camera.position.copy(target).addScaledVector(direction, (1.2 * radius) / Math.sin(fov / 2));
    camera.near = radius / 100;
    camera.far = radius * 100;
    camera.updateProjectionMatrix();
    controls.update();
    p.sceneManager.render();
  }

  async function load(url: string) {
    if (!preview) return;
    const id = ++loadId;
    preview.clear();
    loading = true;
    error = '';
    try {
      const response = await api.get<string>(url, { responseType: 'text' });
      if (id !== loadId) return;
      // PeriLab's importer meshes every move with a positive E word, whatever M82/M83 say; gcode-preview
      // defaults to absolute E and drops moves whose E doesn't grow. Start in relative mode to draw what PeriLab meshes.
      await preview.processGCodeStream('M83\n' + response.data);
      if (id !== loadId) return;
      loading = false;
      fitCamera(preview);
    } catch (cause) {
      if (id !== loadId) return;
      loading = false;
      error = `Can't preview ${filename}: ${cause instanceof Error ? cause.message : String(cause)}`;
    }
  }
</script>

<div class="relative h-full w-full">
  <canvas
    bind:this={canvas}
    class="h-full w-full cursor-grab"
    aria-label="G-code preview of {filename}"
  ></canvas>
  <p role="status" class="text-muted-foreground absolute top-2 left-2 text-xs">
    {loading ? 'Loading G-code…' : ''}
  </p>
  <p role="alert" class="text-destructive absolute top-2 left-2 text-sm">{error}</p>
</div>
