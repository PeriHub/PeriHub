<script lang="ts">
  import { onMount } from 'svelte';
  import WorkspaceShell from '$lib/components/layout/WorkspaceShell.svelte';
  import type { ModelData } from '$lib/client';
  import { bus } from '$lib/utils/bus';
  import { afterNavigate, goto } from '$app/navigation';
  import { page } from '$app/state';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { focusStore } from '$lib/stores/focus-store.svelte';
  import { FOCUSES, owningFocus } from '$lib/focus/registry';
  import { isPredefined, refreshModelFromBackend } from '$lib/utils/modelSync';

  // /perihub?focus=<id> selects a focus. Dropped from the URL, or a reload would undo a later choice.
  afterNavigate(() => {
    const id = page.url.searchParams.get('focus');
    if (!id) return;
    if (FOCUSES.some((f) => f.id === id)) focusStore.select(id);
    goto('/perihub', { replaceState: true });
  });

  async function resetData() {
    const { file } = modelStore.selectedModel;
    const owner = owningFocus();
    if (owner?.model) {
      modelStore.modelData = owner.model.create($state.snapshot(modelStore.modelData) as ModelData);
    } else if (await isPredefined(file)) {
      refreshModelFromBackend(file);
    }
  }

  async function showTutorial() {
    const { driver } = await import('driver.js');
    await import('driver.js/dist/driver.css');

    const tour = driver({
      animate: true,
      overlayOpacity: 0.5,
      showProgress: true,
      steps: [
        {
          element: '#FocusBar',
          popover: {
            title: 'Level of detail',
            description:
              'Basic shows the main settings, Expert shows everything. With more than one focus available, pick your use case here too.',
            side: 'right'
          }
        },
        {
          element: '#ModelActions',
          popover: {
            title: 'Model toolbar',
            description:
              'Generate the mesh for the current settings. Load, save and download models from here too.',
            side: 'right'
          }
        },
        {
          element: '#ExpansionComp',
          popover: {
            title: 'Simulation settings',
            description:
              'Geometry, material, boundary conditions and solver. A green dot means the section has everything it needs.',
            side: 'right'
          }
        },
        {
          element: '#ViewActions',
          popover: {
            title: 'Run and results',
            description:
              'The progress bar shows what is left to do. Run the simulation, then view, plot or download the results.',
            side: 'left'
          }
        },
        {
          element: '#ViewComp',
          popover: {
            title: 'Viewer',
            description: 'The mesh, results and plots appear here.',
            side: 'left'
          }
        },
        {
          element: '#TextActions',
          popover: {
            title: 'Input deck toolbar',
            description: 'Save edits you make to the input deck by hand.',
            side: 'left'
          }
        },
        {
          element: '#TextComp',
          popover: {
            title: 'Input deck and log',
            description: 'The generated input deck, and the solver log while a job runs.',
            side: 'left'
          }
        }
      ]
    });

    tour.drive();
  }

  onMount(() => {
    bus.on('showTutorial' as never, showTutorial);
    bus.on('resetData', resetData);

    // Auto-launch the tour once for first-time visitors instead of relying
    // solely on them discovering the help icon in the header.
    if (!localStorage.getItem('periHubTourSeen')) {
      localStorage.setItem('periHubTourSeen', 'true');
      setTimeout(showTutorial, 600);
    }

    return () => {
      bus.off('showTutorial' as never, showTutorial);
      bus.off('resetData', resetData);
    };
  });
</script>

<svelte:head>
  <title>PeriHub — Model Builder</title>
</svelte:head>

<WorkspaceShell />
