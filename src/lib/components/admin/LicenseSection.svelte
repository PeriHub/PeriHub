<script lang="ts">
  import { adminResetSetting, adminSetLicense } from '$lib/client';
  import type { AdminSettingsResponse } from '$lib/client';
  import { publicConfig } from '$lib/config';
  import Button from '$lib/components/ui/Button.svelte';
  import Input from '$lib/components/ui/Input.svelte';
  import Label from '$lib/components/ui/Label.svelte';
  import { notify } from '$lib/utils/notify';

  let { source }: { source: AdminSettingsResponse['license'] } = $props();

  let key = $state('');
  let secret = $state('');
  let busy = $state(false);

  const status = $derived(
    {
      entered: 'A license is set here.',
      env: 'The license from .env is used. One entered here replaces it.',
      none: 'No license. Everything except the licensed features works without one.'
    }[source]
  );

  async function change(request: () => Promise<unknown>) {
    busy = true;
    try {
      await request();
      // Which features exist is read once at startup. The open model is kept (localStorage).
      window.location.reload();
    } catch (e) {
      notify.apiError(e);
      busy = false;
    }
  }
</script>

<form
  class="grid max-w-lg gap-3"
  onsubmit={(e) => {
    e.preventDefault();
    change(() =>
      adminSetLicense({ requestBody: { license_key: key, content_signing_secret: secret } })
    );
  }}
>
  <div>
    <h3 class="text-base font-semibold">License</h3>
    <p class="text-muted-foreground text-xs">{status}</p>
  </div>
  <div class="grid gap-1.5">
    <Label for="license-key">License key</Label>
    <Input id="license-key" type="password" autocomplete="off" required bind:value={key} />
  </div>
  <div class="grid gap-1.5">
    <Label for="signing-secret">Signing secret</Label>
    <Input id="signing-secret" type="password" autocomplete="off" required bind:value={secret} />
    <p class="text-muted-foreground text-xs">
      Both are stored encrypted and never shown again.
      {#if !publicConfig.desktop}
        They also apply to simulations on the bundled PeriLab (3.1.1 or newer; an older one needs
        them in .env).
      {/if}
    </p>
  </div>
  <div class="flex gap-2">
    <Button type="submit" disabled={busy}>
      {busy ? 'Checking…' : source === 'entered' ? 'Replace license' : 'Save license'}
    </Button>
    {#if source === 'entered'}
      <Button
        type="button"
        variant="outline"
        disabled={busy}
        onclick={() => change(() => adminResetSetting({ key: 'license' }))}>Remove</Button
      >
    {/if}
  </div>
</form>
