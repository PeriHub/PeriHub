<!-- Printed polylines of a KUKA program (`/am/inspect` info.paths), in the shared three scene setup
     (CameraRig, background). G-code gets GcodeView instead, drawn by the gcode-preview library. -->
<script lang="ts">
  import { Canvas, T } from '@threlte/core';
  import * as THREE from 'three';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import CameraRig from '$lib/components/three/CameraRig.svelte';

  let { paths }: { paths: { layer: number; points: number[][] }[] | null } = $props();

  // Segments for LineSegments, plus the flat point list CameraRig fits the camera to.
  const geometry = $derived.by(() => {
    const segments: number[] = [];
    const all: number[] = [];
    for (const { points } of paths ?? []) {
      points.forEach((p, i) => {
        all.push(p[0]!, p[1]!, p[2] ?? 0);
        if (i > 0) segments.push(...points[i - 1]!.slice(0, 3), p[0]!, p[1]!, p[2] ?? 0);
      });
    }
    const line = new THREE.BufferGeometry();
    line.setAttribute('position', new THREE.Float32BufferAttribute(segments, 3));
    return { line, all };
  });
</script>

{#if paths?.length}
  <div class="relative h-full w-full" aria-label="Toolpath preview" role="img">
    <Canvas>
      <CameraRig points={geometry.all} />
      <T.Color attach="background" args={[viewStore.sceneBackground]} />
      <T.LineSegments geometry={geometry.line}>
        <T.LineBasicMaterial color="hotpink" />
      </T.LineSegments>
    </Canvas>
  </div>
{:else}
  <p class="text-muted-foreground p-4 text-sm">Drop a KUKA program to preview its toolpath.</p>
{/if}
