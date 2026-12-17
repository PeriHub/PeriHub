import { expect, test, type Page } from '@playwright/test';
import defaultModel from '../../backend/app/assets/default_model.json' with { type: 'json' };

// No backend in e2e: pretend guest access is on so initAuth() gets a session instead of
// redirecting to /auth/login. /auth/me answers as a member so the full nav (incl. Models) shows.
test.beforeEach(async ({ page }) => {
  // The editor auto-launches its tour on a first visit; its overlay would swallow clicks.
  await page.addInitScript(() => localStorage.setItem('periHubTourSeen', 'true'));
  // No backend: answer what isn't mocked below right away instead of leaving requests hanging.
  await page.route('**/api/**', (route) => route.fulfill({ status: 404, json: { detail: 'e2e' } }));
  await page.route('**/api/config/public', (route) =>
    route.fulfill({
      json: {
        deployment_mode: 'community',
        guest_access: true,
        guest_limits: null,
        oauth_enabled: false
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
});

test('landing page renders and links to main sections', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: /Peridynamics/ })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open the editor' })).toHaveAttribute(
    'href',
    '/perihub'
  );
  const nav = page.getByRole('navigation').first();
  for (const name of ['PeriHub', 'Models', 'Tools', 'Publications']) {
    await expect(nav.getByRole('link', { name })).toBeVisible();
  }
});

test('tools page renders all four calculators', async ({ page }) => {
  await page.goto('/tools');
  await expect(page.getByRole('heading', { level: 1, name: 'Tools' })).toBeVisible();
  for (const name of [
    'Unit systems',
    'Isotropic elastic constants',
    'Orthotropic matrix',
    'Load amplitude'
  ]) {
    await expect(page.getByRole('heading', { level: 2, name })).toBeVisible();
  }
});

test('legal pages render without crashing', async ({ page }) => {
  for (const path of ['/impressum', '/privacy', '/copyright', '/accessibility']) {
    await page.goto(path);
    await expect(page.locator('article.legal-page')).toBeVisible();
  }
});

test('unknown route shows 404', async ({ page }) => {
  await page.goto('/this-route-does-not-exist');
  await expect(page.getByText('404')).toBeVisible();
});

test('workflow page loads with a working-page title', async ({ page }) => {
  await page.goto('/perihub');
  await expect(page).toHaveTitle(/Model Builder/);
});

test('protected route sends anonymous visitors to login', async ({ page }) => {
  await page.route('**/api/config/public', (route) =>
    route.fulfill({
      json: {
        deployment_mode: 'community',
        guest_access: false,
        guest_limits: null,
        oauth_enabled: false
      }
    })
  );
  await page.goto('/auth/login');
  await page.goto('/perihub');
  await expect(page).toHaveURL(/\/auth\/login/);
});

test('header nav link to the editor also gets guarded client-side', async ({ page }) => {
  await page.route('**/api/config/public', (route) =>
    route.fulfill({
      json: {
        deployment_mode: 'community',
        guest_access: false,
        guest_limits: null,
        oauth_enabled: false
      }
    })
  );
  await page.goto('/auth/login');
  await page.locator('header a[href="/perihub"]').first().click();
  await expect(page).toHaveURL(/\/auth\/login/);
});

// A first visit to the editor loads the default model's config from the backend, which replaces modelData
// whenever it arrives - wait for it before editing, or it silently undoes the edits.
async function gotoEditor(page: Page) {
  const configLoaded = page.waitForResponse((r) =>
    /\/models\/[^/]+\/config$/.test(new URL(r.url()).pathname)
  );
  await page.goto('/perihub');
  await configLoaded;
}

// The Solver/Material forms are generated from src/lib/perilab/schema.json (npm run perilab-schema) - this
// pins the resulting show/hide behavior (x-perilab-when) to the schema's actual content instead of only to
// perilab-schema.test.ts's parsing of it.
test('solver and material forms follow the PeriLab schema', async ({ page }) => {
  await gotoEditor(page);
  await page.getByRole('button', { name: 'Solver' }).click();
  // Final Time is required: ParamLabel appends an aria-hidden "*" to the <label> text, which getByLabel's
  // exact match compares against literally - getByRole (name from the accessible-name algorithm, which drops
  // aria-hidden content) avoids that.
  await expect(page.getByRole('spinbutton', { name: 'Final Time', exact: true })).toBeVisible();
  await expect(page.getByRole('spinbutton', { name: 'Number of Steps' })).toHaveCount(0); // default solver is Verlet
  await page.getByRole('combobox', { name: 'Solver', exact: true }).selectOption('Static');
  await expect(page.getByRole('spinbutton', { name: 'Number of Steps' })).toBeVisible();

  // Close the Solver panel first: its own "Duplicate ..." button would otherwise match the add button below
  // before the Material panel has rendered. Not exact: the accordion trigger's accessible name also carries its
  // status dot's title (e.g. "Material Required fields filled in"), so anchor it instead.
  await page.getByRole('button', { name: /^Solver\b/ }).click();
  await expect(page.getByRole('spinbutton', { name: 'Number of Steps' })).toHaveCount(0);
  await page.getByRole('button', { name: /^Material\b/ }).click();
  // The materials depend on the default model (no backend here), so add one and check that
  // (the last): "Add material" creates an isotropic plane stress PD Solid Elastic one, "Duplicate <last>" copies
  // an isotropic default one. getByRole for the same reason as Final Time: C11 is required once anisotropic.
  // Young's Modulus is a textbox: the schema also accepts a data file path for it.
  await page.getByRole('button', { name: /^(Add material|Duplicate )/ }).click();
  await expect(
    page.getByRole('textbox', { name: "Young's Modulus", exact: true }).last()
  ).toBeVisible();
  await expect(page.getByRole('spinbutton', { name: 'C11', exact: true })).toHaveCount(0);
  await page
    .getByRole('combobox', { name: 'Symmetry', exact: true })
    .last()
    .selectOption('anisotropic');
  await expect(page.getByRole('spinbutton', { name: 'C11', exact: true }).last()).toBeVisible();
});

test('a missing required value is marked and counted', async ({ page }) => {
  await gotoEditor(page);
  await page.getByRole('button', { name: 'Blocks' }).click();
  await page.getByLabel('Density of Part').fill('');
  await page.getByLabel('Density of Part').blur();
  await expect(page.getByText(/1 missing/)).toBeVisible();
});

test('a saved model and dark mode load without rebuilding the page or a light flash', async ({
  page
}) => {
  const errors: string[] = [];
  page.on('console', (m) => /hydrat/i.test(m.text()) && errors.push(m.text()));
  // The saved model must differ from the default one, which is what a server-rendered page would show.
  const saved = { ...defaultModel, computes: [], outputs: defaultModel.outputs.slice(0, 1) };
  await page.addInitScript((model) => {
    localStorage.setItem('darkMode', 'true');
    localStorage.setItem('modelData', model);
  }, JSON.stringify(saved));
  let answerConfig = () => {};
  const configHeld = new Promise<void>((resolve) => (answerConfig = resolve));
  await page.route('**/api/config/public', async (route) => {
    await configHeld;
    await route.fulfill({
      json: {
        deployment_mode: 'community',
        guest_access: true,
        guest_limits: null,
        oauth_enabled: false
      }
    });
  });
  await page.goto('/perihub');
  // Dark before the backend has answered anything.
  await expect(page.locator('html')).toHaveClass(/dark/);
  await expect(page.getByRole('button', { name: 'Switch to light mode' })).toBeVisible();
  answerConfig();
  await expect(page.getByRole('group', { name: 'Level of detail' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('clicking a job opens it, asking before it replaces an edited model', async ({ page }) => {
  const model = { ...defaultModel, solvers: structuredClone(defaultModel.solvers) };
  (model.solvers[0]!.params as Record<string, unknown>)['Final Time'] = 0.5;
  await page.route('**/api/jobs/runs', (route) =>
    route.fulfill({
      json: [
        {
          id: 'run-1',
          perilab_job_id: 'job-1',
          model_name: 'PeriHubLogo',
          model_folder_name: 'Default',
          status: 'done',
          model
        }
      ]
    })
  );
  await page.goto('/perihub');
  const finalTime = page.getByRole('spinbutton', { name: 'Final Time', exact: true });
  await page.getByRole('button', { name: /^Solver\b/ }).click();
  await finalTime.fill('0.123');
  await finalTime.blur();
  await page.getByRole('tab', { name: 'Jobs' }).click();
  const job = page.getByRole('cell', { name: 'job-1' });

  // The row's other buttons don't open it.
  await page.getByRole('button', { name: 'Delete', exact: true }).click();
  await page.getByRole('button', { name: 'Cancel', exact: true }).last().click();
  await expect(finalTime).toHaveValue('0.123');

  page.once('dialog', (d) => d.dismiss());
  await job.click();
  await expect(finalTime).toHaveValue('0.123');

  page.once('dialog', (d) => d.accept());
  await job.click();
  await expect(finalTime).toHaveValue('0.5');
  await expect(page.getByRole('tab', { name: 'Log' })).toHaveAttribute('aria-selected', 'true');

  // Unchanged since it was opened: no question (an unexpected dialog would be dismissed and not open it).
  let asked = false;
  page.once('dialog', (d) => ((asked = true), d.dismiss()));
  await page.getByRole('tab', { name: 'Input' }).click();
  await job.click();
  await expect(page.getByRole('tab', { name: 'Log' })).toHaveAttribute('aria-selected', 'true');
  expect(asked).toBe(false);
});

// The header button is on every page; each step needs its area on screen, whatever the layout or collapsed panels.
for (const [layout, width] of [
  ['desktop', 1280],
  ['mobile', 390]
] as const) {
  test(`the tour shows every step on ${layout}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.addInitScript(() => {
      localStorage.setItem('periHubSetupCollapsed', 'true');
      localStorage.setItem('periHubTextCollapsed', 'true');
    });
    await page.goto('/tools');
    await page.getByRole('button', { name: 'Take the tour' }).click();
    await expect(page).toHaveURL(/\/perihub$/);
    const tour = page.getByRole('dialog');
    const areas = [
      'FocusBar',
      'ExpansionComp',
      'ModelActions',
      'ViewActions',
      'ViewComp',
      'TextComp'
    ];
    for (const [i, id] of areas.entries()) {
      await expect(tour.getByText(`Step ${i + 1} of ${areas.length}`)).toBeVisible();
      await expect(page.locator(`#${id}`)).toBeInViewport();
      await expect(tour).toBeInViewport({ ratio: 1 });
      await tour.getByRole('button', { name: /^(Next|Done)$/ }).click();
    }
    await expect(tour).toHaveCount(0);
    await expect(page.getByTestId('tour-spotlight')).toHaveCount(0);
  });
}

test('the tour opens by itself on a first visit, and Escape or Skip closes it', async ({
  page
}) => {
  // Runs after the one in beforeEach, on every load: only forget the tour the first time.
  await page.addInitScript(() => {
    if (!sessionStorage.getItem('visited')) localStorage.removeItem('periHubTourSeen');
    sessionStorage.setItem('visited', 'true');
  });
  await page.goto('/perihub');
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByTestId('tour-spotlight')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByTestId('tour-spotlight')).toHaveCount(0);

  await page.getByRole('button', { name: 'Take the tour' }).click();
  await page.getByRole('button', { name: 'Skip tour' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByTestId('tour-spotlight')).toHaveCount(0);
});

for (const [licence, amEnabled, start] of [
  ['without', false, 'Dogbone'],
  ['with', true, 'PeriHubLogo']
] as const) {
  test(`a first visit ${licence} the additive licence starts with ${start}`, async ({ page }) => {
    await page.route('**/api/config/public', (route) =>
      route.fulfill({
        json: { deployment_mode: 'community', guest_access: true, am_enabled: amEnabled }
      })
    );
    const config = page.waitForRequest(/\/models\/[^/]+\/config$/);
    await page.goto('/perihub');
    expect(new URL((await config).url()).pathname).toContain(`/models/${start}/config`);
  });
}

for (const [service, status] of [
  ['down', 502],
  ['up', 200]
] as const) {
  test(`the renewable energy check with its service ${service}`, async ({ page }) => {
    await page.route('**/api/energy/current', (route) =>
      route.fulfill(status === 200 ? { json: 61.6 } : { status, json: { detail: 'unreachable' } })
    );
    let runs = 0;
    await page.route(/\/api\/jobs(\?.*)?$/, (route) => {
      if (route.request().method() === 'POST') runs++;
      return route.fulfill({ json: { run_id: 'run-1' } });
    });
    await page.route('**/api/workspaces/*/*/status*', (route) =>
      route.fulfill({ json: { created: true, meshfileExist: true } })
    );
    await gotoEditor(page);
    await page.getByRole('button', { name: 'Run simulation' }).click();
    const question = page.getByRole('dialog', { name: 'Run simulation' });
    if (status === 200) {
      await expect(question).toContainText('62%');
      expect(runs).toBe(0);
      await question.getByRole('button', { name: 'Run simulation' }).click();
    }
    await expect.poll(() => runs).toBe(1);
    await expect(question).toHaveCount(0);
  });
}
