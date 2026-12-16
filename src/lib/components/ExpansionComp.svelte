<script lang="ts">
  import { Accordion } from 'bits-ui';
  import { onMount, untrack } from 'svelte';
  import { modelStore } from '$lib/stores/model-store.svelte';
  import { viewStore } from '$lib/stores/view-store.svelte';
  import { bus } from '$lib/utils/bus';
  import { currentFocus, currentLevel, setupFocus } from '$lib/focus/registry';
  import { sectionVisible } from '$lib/focus/level';
  import { sectionStatus } from '$lib/utils/schemaValidation';
  import { missingBySection } from '$lib/perilab/missing';
  import AccordionItem from '$lib/components/ui/AccordionItem.svelte';
  import { PANEL_GROUPS } from '$lib/components/panel-groups';

  // scrollable=true (default, desktop/tablet inside the resizable-feeling
  // flex pane): this component owns its own bounded scroll region and fills
  // whatever height its flex parent gives it.
  // scrollable=false (mobile tab, see WorkspaceShell): renders inline
  // instead, since on mobile the *tab panel* scrolls the whole column -
  // nesting another independently-scrolling region inside that produces a
  // scroll-within-scroll that's awkward on touch.
  let { scrollable = true }: { scrollable?: boolean } = $props();

  // Keyed by section key instead of array index, so state survives
  // PANEL_GROUPS being reordered/extended and can't silently drift out of
  // sync with the number of panels.
  let openPanels = $state<string[]>([]);

  const allGroups = $derived.by(() => {
    const missing = missingBySection(modelStore.modelData);
    return PANEL_GROUPS.map((group) => ({
      ...group,
      sections: group.sections
        .filter((section) => !section.visible || section.visible())
        .map((section) => ({
          ...section,
          missing: missing[section.field] ?? [],
          status: sectionStatus(
            section.field,
            section.schema,
            section.schemaKind,
            modelStore.modelData[section.field],
            section.isUsed,
            section.isReady,
            missing[section.field]?.length ?? 0
          )
        }))
    }));
  });

  const panelGroups = $derived(
    allGroups
      .map((group) => ({
        ...group,
        sections: group.sections.filter((s) =>
          sectionVisible(setupFocus(), currentLevel(), s.key, s.status)
        )
      }))
      .filter((group) => group.sections.length > 0)
      .map((group) => ({
        ...group,
        completeCount: group.sections.filter((s) => s.status === 'complete').length,
        usedCount: group.sections.filter((s) => s.status !== 'unused').length
      }))
  );

  $effect(() => {
    viewStore.setupComplete = allGroups.every((g) =>
      g.sections.every((s) => s.status !== 'incomplete')
    );
  });

  // Open sections are remembered per focus; WorkspaceShell remounts this component when the focus changes.
  const focusId = untrack(() => currentFocus().id);
  const panelsKey = focusId === 'general' ? 'openPanels' : `${focusId}:openPanels`;

  onMount(() => {
    const stored = localStorage.getItem(panelsKey);
    if (stored) {
      try {
        const parsed = JSON.parse(stored);
        if (Array.isArray(parsed) && parsed.every((v) => typeof v === 'string')) {
          openPanels = parsed;
        } else {
          // Legacy positional boolean-array format from before this
          // rewrite - can't be reliably mapped onto named keys, so drop it
          // rather than risk showing the wrong panels open.
          localStorage.removeItem(panelsKey);
        }
      } catch {
        localStorage.removeItem(panelsKey);
      }
    }

    const openHidePanels = () => {
      openPanels =
        openPanels.length > 0 ? [] : panelGroups.flatMap((g) => g.sections.map((s) => s.key));
    };
    bus.on('openHidePanels', openHidePanels);
    return () => bus.off('openHidePanels', openHidePanels);
  });

  $effect(() => {
    if (typeof window !== 'undefined') {
      localStorage.setItem(panelsKey, JSON.stringify(openPanels));
    }
  });
</script>

<div class={scrollable ? 'h-full overflow-y-auto' : ''}>
  <Accordion.Root type="multiple" bind:value={openPanels}>
    {#each panelGroups as group (group.key)}
      <div
        class="border-border bg-muted text-muted-foreground sticky top-0 z-10 flex items-center border-b px-4 py-1.5 text-sm font-medium"
      >
        <span class="flex-1">{group.label}</span>
        <span
          class="font-normal normal-case tabular-nums {group.completeCount === group.usedCount
            ? 'text-success'
            : ''}"
          title="Used sections with all required fields filled in (unused optional sections not counted)"
        >
          {group.completeCount}/{group.usedCount} complete
        </span>
      </div>
      {#each group.sections as section (section.key)}
        <AccordionItem
          value={section.key}
          label={section.label}
          icon={section.icon}
          status={section.status}
          missing={section.missing}
        >
          <section.component />
        </AccordionItem>
      {/each}
    {/each}
  </Accordion.Root>
</div>
