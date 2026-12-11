<script lang="ts">
  import { onMount } from 'svelte';
  import WorkspaceShell from '$lib/components/layout/WorkspaceShell.svelte';
  import ModelActions from '$lib/components/actions/ModelActions.svelte';
  import { PANEL_GROUPS } from '$lib/components/panel-groups';
  import { bus } from '$lib/utils/bus';
  import { modelStore } from '$lib/stores/model-store.svelte';

  // Coming back from /am: its page teardown may run after this page is set up.
  modelStore.useWorkspace('');

  async function showTutorial() {
    const { driver } = await import('driver.js');
    await import('driver.js/dist/driver.css');

    const tour = driver({
      animate: true,
      overlayOpacity: 0.5,
      showProgress: true,
      steps: [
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

    // Auto-launch the tour once for first-time visitors instead of relying
    // solely on them discovering the help icon in the header.
    if (!localStorage.getItem('periHubTourSeen')) {
      localStorage.setItem('periHubTourSeen', 'true');
      setTimeout(showTutorial, 600);
    }

    return () => bus.off('showTutorial' as never, showTutorial);
  });
</script>

<svelte:head>
  <title>PeriHub — Model Builder</title>
</svelte:head>

{#snippet modelActions()}
  <ModelActions />
{/snippet}

<WorkspaceShell setupActions={modelActions} groups={PANEL_GROUPS} />
