<!--
Thin host for the <Canvas> - just forwards resetCamera()/fitToPoints() calls
down to Scene.svelte, which does the actual work. Kept as a separate outer
component because everything that calls useThrelte() (camera fitting,
invalidate() on manual buffer writes) has to be a genuine child of <Canvas>,
and this component itself, despite writing <Canvas> in its own template,
is not one - it's Canvas's parent.
-->
<script lang="ts">
  import { Canvas } from '@threlte/core';
  import Scene from '$lib/components/three/Scene.svelte';

  interface Props {
    points: ArrayLike<number>;
    values: ArrayLike<number>;
    radius: number;
    resolution: number;
    minValue: number;
    maxValue: number;
    onpick?: (position: [number, number, number]) => void;
  }

  let { points, values, radius, resolution, minValue, maxValue, onpick }: Props = $props();

  let scene: Scene | undefined = $state();

  // Called from the parent via bind:this={scene}; scene.resetCamera().
  export function resetCamera() {
    scene?.resetCamera();
  }

  export function fitToPoints(direction?: [number, number, number]) {
    scene?.fitToPoints(direction);
  }

  export function snapshot(transparent: boolean) {
    return scene?.snapshot(transparent);
  }
</script>

<Canvas>
  <Scene bind:this={scene} {points} {values} {radius} {resolution} {minValue} {maxValue} {onpick} />
</Canvas>
