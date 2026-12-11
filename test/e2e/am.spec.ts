import { expect, test, type Page } from '@playwright/test';

// Under WSL Chromium sometimes aborts in-flight requests with ERR_NETWORK_CHANGED; a retry gets past it.
test.describe.configure({ retries: 2 });

// No backend in e2e (same route-mock pattern as smoke.spec.ts); the licence is mocked via /config/public.
async function mockBackend(page: Page, amEnabled: boolean) {
  await page.addInitScript(() => localStorage.setItem('periHubTourSeen', 'true'));
  await page.route('**/api/config/public', (route) =>
    route.fulfill({
      json: {
        deployment_mode: 'enterprise',
        guest_access: true,
        guest_limits: null,
        oauth_enabled: false,
        am_enabled: amEnabled
      }
    })
  );
  await page.route('**/api/auth/guest', (route) =>
    route.fulfill({
      json: { token: 'e2e-token', user_id: 'e2e', display_name: 'e2e', role: 'member' }
    })
  );
  await page.route('**/api/auth/me', (route) =>
    route.fulfill({
      json: {
        user_id: 'e2e',
        email: null,
        display_name: 'e2e',
        role: 'member',
        auth_provider: 'local',
        org_id: null
      }
    })
  );
  await page.route('**/api/library/**', (route) => route.fulfill({ json: [] }));
  // No backend: answer fast instead of leaving requests in flight (they fail with ERR_NETWORK_CHANGED
  // in WSL, taking the route chunk loads of a client-side navigation down with them).
  await page.route('**/api/models/**', (route) =>
    route.fulfill({ status: 404, json: { detail: 'e2e' } })
  );
}

test('without the licence /am redirects to the editor and has no nav entry', async ({ page }) => {
  await mockBackend(page, false);
  await page.goto('/am');
  await expect(page).toHaveURL(/\/perihub$/);
  await expect(page.locator('header a[href="/am"]')).toHaveCount(0);
});

test('with the licence the nav shows AM', async ({ page }) => {
  await mockBackend(page, true);
  await page.goto('/perihub');
  await expect(page.locator('header nav a[href="/am"]')).toBeVisible();
});

async function mockUpload(page: Page) {
  await mockBackend(page, true);
  await page.route('**/api/workspaces/**', (route) => {
    if (route.request().method() === 'POST') return route.fulfill({ json: {} });
    return route.fulfill({ body: 'G1 X0 Y0\nG1 X10 Y0 E0.4\n', contentType: 'text/plain' });
  });
  // After the generic workspaces route (later routes win): the status poll must say the mesh exists,
  // or the Model tab falls back to the preview image.
  await page.route(/\/api\/workspaces\/.*\/status/, (route) =>
    route.fulfill({ json: { created: true, meshfileExist: true } })
  );
  await page.route('**/api/am/inspect', (route) =>
    route.fulfill({
      json: {
        info: { layer_count: 2, paths: [] },
        recommendation: {
          sampling: 0.8,
          width: 1.6,
          height: 0.8,
          horizon: 2.4,
          final_time: 55,
          output_steps: 100,
          width_guessed: true,
          capped: false,
          expected_nodes: 1234
        }
      }
    })
  );
}

async function dropGcode(page: Page) {
  await page.goto('/am');
  await page
    .locator('input[type="file"][accept=".gcode,.src"]')
    .setInputFiles('test/e2e/fixtures/small.gcode');
  await expect(page.getByRole('status').filter({ hasText: 'Recommended' })).toContainText(
    'strand width guessed'
  );
}

// Each page remembers its open sections, so only click when the section is collapsed.
async function openSection(page: Page, name: RegExp) {
  const header = page.getByRole('button', { name });
  if ((await header.getAttribute('aria-expanded')) !== 'true') await header.click();
}

test('a dropped G-code file fills the recommended sampling and shows the preview', async ({
  page
}) => {
  await mockUpload(page);
  await dropGcode(page);
  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
  await expect(page.getByLabel('G-code preview of small.gcode')).toBeVisible();
});

test('a reload of /am keeps the uploaded program and the recommendation', async ({ page }) => {
  await mockUpload(page);
  await dropGcode(page);
  await page.reload();
  await expect(page.getByText('small.gcode').first()).toBeVisible();
  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
});

test('after a reload the hint, the preset and the recommendation for a process change are kept', async ({
  page
}) => {
  await mockUpload(page);
  await page.route('**/api/library/**', (route) =>
    route.fulfill({
      json: [
        { id: 'p1', name: 'PA12', tags: ['am'], properties: { am: { block: { Density: 1000 } } } }
      ]
    })
  );
  await dropGcode(page);
  await page.locator('#am-preset').selectOption('p1');
  await page.reload();

  await expect(page.getByRole('status').filter({ hasText: 'Recommended' })).toContainText(
    'strand width guessed'
  );
  await expect(page.locator('#am-preset')).toHaveValue('p1');

  await page.locator('#am-process').selectOption('Goldak');
  await openSection(page, /^Blocks\b/);
  await expect(page.getByRole('spinbutton', { name: /^Horizon of/ })).toHaveValue('2.4');
  await expect(page.getByRole('spinbutton', { name: /^Density of/ })).toHaveValue('1000');
});

test('Open in full editor lands on /perihub with the AM deck and no error', async ({ page }) => {
  await mockUpload(page);
  page.on('dialog', (d) => d.accept());
  await dropGcode(page);
  await page.getByRole('button', { name: 'Open in full editor' }).click();
  await expect(page).toHaveURL(/\/perihub$/);
  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
  await expect(page.locator('[data-sonner-toast][data-type="error"]')).toHaveCount(0);
});

// One results frame in the binary format of GET /results/points: uint32 header length, JSON header padded
// to a multiple of 4, then float32 points and values (two nodes).
function resultsFrame(variables: string[]) {
  const json = Buffer.from(
    JSON.stringify({
      count: 2,
      variables,
      number_of_steps: 3,
      min_value: 0,
      max_value: 1,
      time: 0.5
    })
  );
  const header = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 0x20)]);
  const length = Buffer.alloc(4);
  length.writeUInt32LE(header.length);
  const body = Buffer.alloc(32);
  [0, 0, 0, 1, 0, 0, 0, 1].forEach((value, i) => body.writeFloatLE(value, 4 * i));
  return Buffer.concat([length, header, body]);
}

async function openResults(page: Page, variables: string[]) {
  const urls: string[] = [];
  await mockBackend(page, true);
  await page.route(/\/api\/workspaces\/.*\/status/, (route) =>
    route.fulfill({ json: { created: true, meshfileExist: true, results: true, run_id: 'r1' } })
  );
  await page.route(/\/api\/results\/points/, (route) => {
    urls.push(route.request().url());
    return route.fulfill({
      body: resultsFrame(variables),
      contentType: 'application/octet-stream'
    });
  });
  await page.route('**/api/am/report*', (route) => {
    urls.push(route.request().url());
    return route.fulfill({
      json: {
        layers: [
          { layer: 1, nodes: 100, flagged: 0, max_exceedance: 0 },
          { layer: 2, nodes: 100, flagged: 10, max_exceedance: 5 }
        ],
        ranges: [{ layer: 2, first_line: 3, last_line: 4, nodes: 10, max_exceedance: 5 }],
        total_nodes: 200,
        flagged_nodes: 10,
        files: ['hot_spots.csv']
      }
    });
  });
  await page.goto('/perihub');
  await page.getByRole('tab', { name: 'Results' }).click();
  return urls;
}

test('a result with a Layer field gets the layer slider, critical toggle and AM panel', async ({
  page
}) => {
  const urls = await openResults(page, ['Temperature', 'Layer', 'Source_Line', 'HDT Critical']);
  const panel = page.getByTestId('am-results-panel');
  await expect(panel).toBeVisible();
  await expect(panel.getByText('hot_spots.csv')).toBeVisible();
  await expect(panel.getByTestId('am-summary')).toHaveText(
    '200 nodes · 2 layers · 5.0 % flagged · worst: layers 2'
  );

  await page.getByLabel('Layers').selectOption('only');
  await page.locator('#results-layer').fill('2');
  await expect
    .poll(() => urls.some((u) => /range_variable=Layer/.test(u) && /range_min=2/.test(u)))
    .toBe(true);

  await page.getByLabel('Critical nodes only').check();
  await expect.poll(() => urls.some((u) => /filter=HDT(\+|%20)Critical/.test(u))).toBe(true);

  await panel.getByRole('button', { name: /Lines 3-4/ }).click();
  await expect
    .poll(() =>
      urls.some(
        (u) =>
          /range_variable=Source_Line/.test(u) && /range_min=3/.test(u) && /range_max=4/.test(u)
      )
    )
    .toBe(true);
});

test('a result without a Layer field looks like before', async ({ page }) => {
  const urls = await openResults(page, ['Displacements', 'Damage', 'Temperature']);
  await expect(page.locator('#results-variable')).toBeVisible();
  await expect(page.getByLabel('Layers')).toHaveCount(0);
  await expect(page.getByLabel('Critical nodes only')).toHaveCount(0);
  await expect(page.getByTestId('am-results-panel')).toHaveCount(0);
  expect(urls.some((u) => u.includes('/am/report'))).toBe(false);
});

test('resizing across the 1024 px breakpoint keeps /am on its own deck', async ({ page }) => {
  await mockUpload(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await dropGcode(page);
  await page.setViewportSize({ width: 800, height: 800 });
  await page.setViewportSize({ width: 1280, height: 800 });

  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
  await expect(page.getByText('small.gcode').first()).toBeVisible();
  // /perihub's saved model is untouched.
  expect(await page.evaluate(() => localStorage.getItem('modelData'))).not.toContain('"AmPrint"');
  expect(await page.evaluate(() => localStorage.getItem('selectedModel'))).not.toContain('AmPrint');
});

test('/am and /perihub keep separate models', async ({ page }) => {
  await mockBackend(page, true);
  await page.goto('/perihub');

  const finalTime = () => page.getByRole('spinbutton', { name: 'Final Time', exact: true });
  // Each page remembers its open sections, so only click when the Solver section is collapsed.
  const openSolver = async () => {
    const header = page.getByRole('button', { name: /^Solver\b/ });
    if ((await header.getAttribute('aria-expanded')) !== 'true') await header.click();
  };
  await openSolver();
  await finalTime().fill('0.123');
  await finalTime().blur();

  await page.locator('header nav a[href="/am"]').click();
  await expect(page).toHaveURL(/\/am$/);
  await openSolver();
  await finalTime().fill('0.5');
  await finalTime().blur();

  await page.locator('header nav a[href="/perihub"]').click();
  await expect(page).toHaveURL(/\/perihub$/);
  await openSolver();
  await expect(finalTime()).toHaveValue('0.123');

  await page.locator('header nav a[href="/am"]').click();
  await openSolver();
  await expect(finalTime()).toHaveValue('0.5');
});
