<script lang="ts">
  import { onMount } from 'svelte';
  import { adminGetSettings, adminResetSetting, adminUpdateSettings } from '$lib/client';
  import type { AdminSettingsResponse } from '$lib/client';
  import { publicConfig } from '$lib/config';
  import Button from '$lib/components/ui/Button.svelte';
  import Input from '$lib/components/ui/Input.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import Select from '$lib/components/ui/Select.svelte';
  import Toggle from '$lib/components/ui/Toggle.svelte';
  import { notify } from '$lib/utils/notify';
  import DataFolderSection from './DataFolderSection.svelte';
  import LicenseSection from './LicenseSection.svelte';

  let settings = $state<AdminSettingsResponse | null>(null);
  let savedUrl = '';

  /** Whether an external PeriLab exists is read once at startup. The open model is kept (localStorage). */
  function reloadIfUrlChanged() {
    if (settings && settings.external_perilab_url !== savedUrl) window.location.reload();
  }

  type GuestLimitKey =
    | 'guest_max_nodes'
    | 'guest_max_output_steps'
    | 'guest_max_job_minutes'
    | 'guest_max_concurrent_jobs'
    | 'guest_retention_days';
  const guestLimitFields: [GuestLimitKey, string, string][] = [
    ['guest_max_nodes', 'Max. nodes per model', ''],
    ['guest_max_output_steps', 'Max. output steps', 'Bounds the result size.'],
    ['guest_max_job_minutes', 'Max. job duration (minutes)', 'Longer guest jobs are cancelled.'],
    ['guest_max_concurrent_jobs', 'Max. concurrent jobs per guest', ''],
    ['guest_retention_days', 'Delete guests after (days)', 'Removes the account and its data.']
  ];

  async function save() {
    if (!settings) return;
    try {
      // `overridden` and `license` ride along and are ignored by the backend.
      settings = await adminUpdateSettings({ requestBody: settings });
      notify.positive('Settings saved');
      reloadIfUrlChanged();
    } catch (e) {
      notify.apiError(e);
    }
  }

  async function reset(key: string) {
    if (!settings) return;
    try {
      const fresh = await adminResetSetting({ key });
      // Only this field: the others may hold unsaved input.
      settings = {
        ...settings,
        [key]: fresh[key as keyof typeof fresh],
        overridden: fresh.overridden
      };
      if (key === 'external_perilab_url') reloadIfUrlChanged();
    } catch (e) {
      notify.apiError(e);
    }
  }

  onMount(async () => {
    settings = await adminGetSettings().catch((e) => {
      notify.apiError(e);
      return null;
    });
    savedUrl = settings?.external_perilab_url ?? '';
  });
</script>

{#snippet source(key: string)}
  <span class="text-muted-foreground text-xs font-normal">
    {#if settings?.overridden.includes(key)}
      (set here,
      <button type="button" class="underline" onclick={() => reset(key)}>
        {publicConfig.desktop ? 'reset' : 'reset to .env'}</button
      >)
    {:else}
      ({publicConfig.desktop ? 'default' : 'from .env or default'})
    {/if}
  </span>
{/snippet}

{#if settings}
  <div class="mb-8 grid gap-8">
    <LicenseSection source={settings.license} />
    <DataFolderSection />
  </div>
  <form
    class="grid max-w-lg gap-5"
    onsubmit={(e) => {
      e.preventDefault();
      save();
    }}
  >
    <h3 class="text-base font-semibold">Simulations</h3>
    <div class="grid gap-1.5">
      <Label for="max-cores">Cores per simulation {@render source('max_cores_per_job')}</Label>
      <Input id="max-cores" type="number" min="0" bind:value={settings.max_cores_per_job} />
      <p class="text-muted-foreground text-xs">
        Processes × threads a simulation may use on {publicConfig.desktop
          ? 'this PC'
          : 'the bundled PeriLab'}. 0 disables the limit.
      </p>
    </div>
    <div class="grid gap-1.5">
      <Label for="perilab-url">External PeriLab URL {@render source('external_perilab_url')}</Label>
      <Input
        id="perilab-url"
        type="url"
        placeholder="https://perilab.example.com"
        bind:value={settings.external_perilab_url}
      />
      <p class="text-muted-foreground text-xs">
        {publicConfig.desktop
          ? 'When set, you can choose to run simulations there instead of on this PC.'
          : 'When set, users can choose to run jobs here instead of on the bundled PeriLab.'}
      </p>
    </div>
    {#if !publicConfig.desktop}
      <div class="grid gap-1.5">
        <Label for="max-local"
          >Max. concurrent jobs (instance) {@render source('max_concurrent_local_jobs')}</Label
        >
        <Input
          id="max-local"
          type="number"
          min="1"
          bind:value={settings.max_concurrent_local_jobs}
        />
      </div>
      <div class="grid gap-1.5">
        <Label for="max-user">
          Max. concurrent jobs per user {@render source('max_concurrent_jobs_per_user')}
        </Label>
        <Input
          id="max-user"
          type="number"
          min="0"
          bind:value={settings.max_concurrent_jobs_per_user}
        />
        <p class="text-muted-foreground text-xs">0 disables the per-user limit.</p>
      </div>
      <div class="flex items-center gap-2">
        <Toggle
          label="Allow email & password signups (SSO logins always get an account)"
          bind:checked={settings.signup_open}
        />
        {@render source('signup_open')}
      </div>
      <div class="grid gap-1.5">
        <Label for="default-role">Role for new users {@render source('default_role')}</Label>
        <Select id="default-role" bind:value={settings.default_role}>
          <option value="member">member</option>
          <option value="viewer">viewer</option>
        </Select>
      </div>
      <div class="grid gap-1.5">
        <Label for="cluster-hosts">Cluster hosts {@render source('cluster_allowed_hosts')}</Label>
        <Input
          id="cluster-hosts"
          placeholder="cara.dlr.de"
          bind:value={settings.cluster_allowed_hosts}
        />
        <p class="text-muted-foreground text-xs">
          Comma-separated SSH hosts users may submit Slurm jobs to with their own login. Empty turns
          cluster jobs off.
        </p>
      </div>
      <h3 class="mt-4 text-base font-semibold">Guest access</h3>
      <div class="flex items-center gap-2">
        <Toggle
          label="Let visitors use PeriHub without an account"
          bind:checked={settings.guest_access}
        />
        {@render source('guest_access')}
      </div>
      {#each guestLimitFields as [key, label, hint] (key)}
        <div class="grid gap-1.5">
          <Label for={key}>{label} {@render source(key)}</Label>
          <Input id={key} type="number" min="1" bind:value={settings[key]} />
          {#if hint}<p class="text-muted-foreground text-xs">{hint}</p>{/if}
        </div>
      {/each}
    {/if}
    <div>
      <Button type="submit">Save</Button>
    </div>
  </form>
{/if}
