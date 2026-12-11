<!--
Everything that must live INSIDE <Canvas> for the Results view - camera rig,
lights, background and the sphere cloud colored by the continuous legend
gradient.
-->
<script lang="ts">
  import { T, useThrelte } from '@threlte/core';
  import * as THREE from 'three';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import CameraRig from './CameraRig.svelte';
  import SphereCloud from './SphereCloud.svelte';
  import { valueToColor } from './colorTransfer';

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

  let cameraRig: CameraRig | undefined = $state();
  let cloud: SphereCloud | undefined = $state();

  // Called from the parent via bind:this={scene}; scene.resetCamera().
  export function resetCamera() {
    cameraRig?.resetCamera();
  }

  export function fitToPoints(direction?: [number, number, number]) {
    cameraRig?.fitToPoints(direction);
  }

  const { renderer, scene, camera, invalidate } = useThrelte();

  // The current view as a 2D canvas. Rendered here and copied in the same task, so the WebGL drawing buffer
  // needs no preserveDrawingBuffer; the renderer has alpha, so no background means transparent pixels.
  export function snapshot(transparent: boolean): HTMLCanvasElement {
    const background = scene.background;
    if (transparent) scene.background = null;
    renderer.render(scene, camera.current);
    const source = renderer.domElement;
    const image = document.createElement('canvas');
    image.width = source.width;
    image.height = source.height;
    image.getContext('2d')!.drawImage(source, 0, 0);
    scene.background = background;
    invalidate();
    return image;
  }

  // A click (pointer barely moved since press, so not an orbit drag) picks the point under the cursor.
  $effect(() => {
    if (!onpick) return;
    const element = renderer.domElement;
    let down: [number, number] | undefined;
    const ondown = (e: PointerEvent) =>
      (down = e.button === 0 ? [e.clientX, e.clientY] : undefined);
    // On window: the camera controls capture the pointer, so the canvas never sees the pointerup.
    const onup = (e: PointerEvent) => {
      const start = down;
      down = undefined;
      if (e.button !== 0 || !start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 4)
        return;
      const rect = element.getBoundingClientRect();
      const ndc = new THREE.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        -((e.clientY - rect.top) / rect.height) * 2 + 1
      );
      const raycaster = new THREE.Raycaster();
      raycaster.setFromCamera(ndc, camera.current);
      const i = cloud?.pick(raycaster);
      if (i !== undefined) onpick([points[3 * i]!, points[3 * i + 1]!, points[3 * i + 2]!]);
    };
    element.addEventListener('pointerdown', ondown);
    window.addEventListener('pointerup', onup);
    return () => {
      element.removeEventListener('pointerdown', ondown);
      window.removeEventListener('pointerup', onup);
    };
  });

  const colorFor = $derived((value: number, target: THREE.Color) =>
    valueToColor(value, minValue, maxValue, target)
  );
</script>

<CameraRig bind:this={cameraRig} {points} />

<T.AmbientLight intensity={0.7} />
<T.DirectionalLight position={[10, 10, 10]} intensity={0.9} />

<T.Color attach="background" args={[viewStore.sceneBackground]} />

<SphereCloud bind:this={cloud} {points} {values} {radius} {resolution} {colorFor} />
