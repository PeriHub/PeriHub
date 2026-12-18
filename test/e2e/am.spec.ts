import { expect, test, type Page } from '@playwright/test';

// Under WSL Chromium sometimes aborts in-flight requests with ERR_NETWORK_CHANGED; a retry gets past it.
test.describe.configure({ retries: 2 });

// No backend in e2e (same route-mock pattern as smoke.spec.ts); the licence is mocked via /config/public.
async function mockBackend(page: Page, amEnabled: boolean) {
  await page.addInitScript(() => localStorage.setItem('periHubTourSeen', 'true'));
  // No backend: answer what isn't mocked below right away instead of leaving requests hanging.
  await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: { detail: 'e2e' } }));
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
  // PeriHubLogo is predefined although its mesh is uploaded (see isPredefined).
  await page.route('**/api/models', (route) =>
    route.fulfill({ json: [{ file: 'PeriHubLogo', title: 'PeriHub Logo' }] })
  );
}

test('without the licence /am opens the workspace without a focus choice', async ({ page }) => {
  await mockBackend(page, false);
  await page.goto('/am');
  await expect(page).toHaveURL(/\/perihub$/);
  await expect(page.getByRole('group', { name: 'Level of detail' })).toBeVisible();
  await expect(page.getByLabel('Focus')).toHaveCount(0);
});

test('with the licence /am selects the AM focus, which is remembered', async ({ page }) => {
  await mockBackend(page, true);
  await page.goto('/am');
  await expect(page).toHaveURL(/\/perihub$/);
  await expect(page.getByLabel('Focus')).toHaveValue('am');
  await page.reload();
  await expect(page.getByLabel('Focus')).toHaveValue('am');
  await expect(page.getByRole('button', { name: 'Basic' })).toHaveAttribute('aria-pressed', 'true');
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
  await page.route('**/api/am/inspect', async (route) => {
    await inspectHeld;
    await route.fulfill({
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
    });
  });
}

let answerInspect = () => {};
let inspectHeld = Promise.resolve();

async function dropGcode(page: Page) {
  await page.goto('/am');
  await page.getByRole('button', { name: 'Start AM print model' }).click();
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
  // PeriLab takes a while: until it answers, the corner says what is going on.
  inspectHeld = new Promise((resolve) => (answerInspect = resolve));
  await page.goto('/am');
  await page.getByRole('button', { name: 'Start AM print model' }).click();
  await page
    .locator('input[type="file"][accept=".gcode,.src"]')
    .setInputFiles('test/e2e/fixtures/small.gcode');
  await expect(page.getByText('Reading the program: mesh and time step…')).toBeVisible();
  answerInspect();
  inspectHeld = Promise.resolve();
  await expect(page.getByText('small.gcode is read')).toBeVisible();
  await expect(page.getByText('Reading the program')).toHaveCount(0);
  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
  await expect(page.getByLabel('G-code preview of small.gcode')).toBeVisible();
});

test('a reload keeps the uploaded program and the recommendation', async ({ page }) => {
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

test('switching the focus keeps the model', async ({ page }) => {
  await mockUpload(page);
  await dropGcode(page);
  await page.getByLabel('Focus').selectOption('general');
  await expect(page.getByRole('button', { name: /^Model\b/ })).toBeVisible();
  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');

  await page.getByLabel('Focus').selectOption('am');
  await expect(page.getByText('small.gcode').first()).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Recommended' })).toBeVisible();
  await expect(page.locator('[data-sonner-toast][data-type="error"]')).toHaveCount(0);
});

test('starting an AM model asks before replacing an edited one', async ({ page }) => {
  await mockBackend(page, true);
  await page.goto('/perihub');
  const finalTime = page.getByRole('spinbutton', { name: 'Final Time', exact: true });
  await openSection(page, /^Solver\b/);
  await finalTime.fill('0.123');
  await finalTime.blur();
  await page.getByLabel('Focus').selectOption('am');

  page.once('dialog', (d) => d.dismiss());
  await page.getByRole('button', { name: 'Start AM print model' }).click();
  await openSection(page, /^Solver\b/);
  await expect(finalTime).toHaveValue('0.123');

  page.once('dialog', (d) => d.accept());
  await page.getByRole('button', { name: 'Start AM print model' }).click();
  await expect(page.locator('#am-process')).toBeVisible();
  await expect(finalTime).not.toHaveValue('0.123');
});

test('a program dropped on a predefined AM example starts an own model', async ({ page }) => {
  await mockUpload(page);
  const uploads: string[] = [];
  page.on('request', (r) => {
    if (r.method() === 'POST' && r.url().endsWith('/files')) uploads.push(r.url());
  });
  await dropGcode(page);
  // Same deck, but as the example the backend ships.
  await page.evaluate(() =>
    localStorage.setItem('selectedModel', '{"title":"PeriHub Logo","file":"PeriHubLogo"}')
  );
  await page.reload();
  page.on('dialog', (d) => d.accept());
  await page
    .locator('input[type="file"][accept=".gcode,.src"]')
    .setInputFiles('test/e2e/fixtures/small.gcode');
  await expect.poll(() => uploads.length).toBe(2);
  expect(uploads[1]).toContain('/workspaces/AmPrint/');
});

test('Basic hides unused sections and optional parameters, Expert shows them', async ({ page }) => {
  await mockBackend(page, true);
  await page.goto('/perihub');
  const contact = page.getByRole('button', { name: /^Contact\b/ });
  await expect(contact).toBeVisible();
  await page.getByRole('button', { name: 'Basic' }).click();
  await expect(contact).toHaveCount(0);

  await openSection(page, /^Solver\b/);
  const more = page.getByRole('button', { name: /^Show \d+ more$/ });
  const before = await more.count();
  expect(before).toBeGreaterThan(0);
  await more.first().click();
  await expect(more).toHaveCount(before - 1);

  await page.getByRole('button', { name: 'Expert' }).click();
  await expect(contact).toBeVisible();
  await expect(more).toHaveCount(0);
});

// One results frame in the binary format of GET /results/points: uint32 header length, JSON header padded
// to a multiple of 4, then float32 points and values (two nodes).
function resultsFrame(variables: string[]) {
  const json = Buffer.from(
    JSON.stringify({
      count: 2,
      variables,
      vectors: variables.filter((v) => v === 'Displacements'),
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

async function openResults(page: Page, variables: string[], focus = 'am') {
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
  await page.goto(`/perihub?focus=${focus}`);
  await page.getByRole('tab', { name: 'Results' }).click();
  return urls;
}

test('a result with a Layer field gets the layer slider, critical toggle and a Hot spots tab', async ({
  page
}) => {
  const urls = await openResults(page, ['Temperature', 'Layer', 'Source_Line', 'HDT Critical']);
  const panel = page.getByTestId('am-results-panel');
  const tab = page.getByRole('tab', { name: 'Hot spots' });
  await expect(panel).toBeHidden(); // opening the results doesn't take the input deck / log away
  await tab.click();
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

  await page.getByRole('button', { name: 'Critical nodes only' }).click();
  await expect.poll(() => urls.some((u) => /filter=HDT(\+|%20)Critical/.test(u))).toBe(true);

  await page.getByRole('tab', { name: 'Jobs' }).click();
  await expect(tab).toHaveCount(0);
  await expect(page.getByRole('tab', { name: 'Input' })).toHaveAttribute('data-state', 'active');
});

test('3D view and Hot spots tab work together', async ({ page }) => {
  const urls = await openResults(page, ['Temperature', 'Layer']);
  await page.route(/\/api\/results\/.*history/, (route) =>
    route.fulfill({ json: { times: [0, 1, 2], values: [300, 500, 400] } })
  );
  const panel = page.getByTestId('am-results-panel');
  // The slider knows the layer count although the tab was never opened.
  await page.getByLabel('Layers').selectOption('upTo');
  await expect(page.locator('#results-layer')).toHaveAttribute('max', '2');

  // A click in the plot filters the 3D view.
  await page.getByRole('tab', { name: 'Hot spots' }).click();
  await panel.locator('svg').first().hover();
  const box = (await panel.boundingBox())!;
  await page.mouse.move(box.x + box.width - 60, box.y + box.height / 2);
  await page.mouse.click(box.x + box.width - 60, box.y + box.height / 2);
  await expect.poll(() => urls.some((u) => /range_min=2/.test(u))).toBe(true);
  await expect(page.getByLabel('Layers')).toHaveValue('only');

  // A click on a node opens the tab, also when the pane is collapsed.
  await page.getByRole('tab', { name: 'Log' }).click();
  await page.getByTitle('Collapse input/log panel').click();
  const canvas = (await page
    .locator('#ViewComp canvas')
    .filter({ visible: true })
    .first()
    .boundingBox())!;
  await expect(async () => {
    for (const f of [0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7])
      await page.mouse.click(canvas.x + canvas.width * f, canvas.y + canvas.height / 2);
    await expect(panel).toBeVisible({ timeout: 500 });
  }).toPass();
  await expect(page.getByRole('button', { name: 'Node temperature' })).toHaveAttribute(
    'aria-pressed',
    'true'
  );
});

test('in the General focus a Layer result has the layer filter but no AM panel', async ({
  page
}) => {
  const urls = await openResults(page, ['Temperature', 'Layer'], 'general');
  await page.getByLabel('Layers').selectOption('only');
  await page.locator('#results-layer').fill('150');
  await expect.poll(() => urls.some((u) => /range_min=150/.test(u))).toBe(true);
  await expect(page.getByTestId('am-results-panel')).toHaveCount(0);
});

test('a result without a Layer field looks like before', async ({ page }) => {
  const urls = await openResults(page, ['Displacements', 'Damage', 'Temperature']);
  await expect(page.locator('#results-variable')).toBeVisible();

  // Axis only for vectors.
  await expect(page.locator('#results-axis')).toBeVisible();
  await page.locator('#results-variable').selectOption('Temperature');
  await expect(page.locator('#results-axis')).toHaveCount(0);

  // The colour range is set on the colour bar.
  await page.getByRole('button', { name: 'Colour range' }).click();
  await page.getByLabel('Max.').fill('42');
  await expect.poll(() => urls.some((u) => /color_bar_max=42/.test(u))).toBe(true);
  await page.getByRole('button', { name: 'Reset to auto' }).click();
  await expect.poll(() => /color_bar_max/.test(urls.at(-1)!)).toBe(false);
  await expect(page.getByLabel('Layers')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Critical nodes only' })).toHaveCount(0);
  await expect(page.getByTestId('am-results-panel')).toHaveCount(0);
  expect(urls.some((u) => u.includes('/am/report'))).toBe(false);
});

test('resizing across the 1024 px breakpoint keeps the AM deck', async ({ page }) => {
  await mockUpload(page);
  await page.setViewportSize({ width: 1280, height: 800 });
  await dropGcode(page);
  await page.setViewportSize({ width: 800, height: 800 });
  await page.setViewportSize({ width: 1280, height: 800 });

  await openSection(page, /^Discretization\b/);
  await expect(page.getByRole('spinbutton', { name: 'Sampling' })).toHaveValue('0.8');
  await expect(page.getByText('small.gcode').first()).toBeVisible();
});
