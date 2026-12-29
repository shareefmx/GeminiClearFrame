import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';

const currentDir = path.dirname(fileURLToPath(import.meta.url));
const pythonBin = fs.existsSync(path.resolve(currentDir, '../../.venv/bin/python'))
  ? path.resolve(currentDir, '../../.venv/bin/python')
  : 'python3';

function makeFixtures(tmpDir: string): { aiPng: string; camJpg: string } {
  const aiPng = path.join(tmpDir, 'e2e_a1111.png');
  const camJpg = path.join(tmpDir, 'e2e_camera_gps.jpg');

  execFileSync(pythonBin, [
    '-c',
    `
from PIL import Image, PngImagePlugin
info = PngImagePlugin.PngInfo()
info.add_text("parameters", "mountain sunrise\\nSteps: 20, Sampler: Euler, CFG scale: 7, Seed: 7")
Image.new("RGB", (64, 64), (30, 80, 140)).save(${JSON.stringify(aiPng)}, "PNG", pnginfo=info)
Image.new("RGB", (80, 80), (140, 110, 70)).save(${JSON.stringify(camJpg)}, "JPEG", quality=92)
`,
  ]);

  execFileSync('exiftool', [
    '-overwrite_original',
    '-Make=Canon',
    '-GPSLatitude=37.7749',
    '-GPSLatitudeRef=N',
    '-GPSLongitude=122.4194',
    '-GPSLongitudeRef=W',
    camJpg,
  ]);

  return { aiPng, camJpg };
}

test.describe('ProvenanceDesk E2E workflows', () => {
  let tmpDir: string;
  let aiPng: string;
  let camJpg: string;

  test.beforeAll(() => {
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'provlog-e2e-'));
    ({ aiPng, camJpg } = makeFixtures(tmpDir));
  });

  test.afterAll(() => {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  test('Upload -> Inspect -> View evidence -> View report -> History search & delete', async ({
    page,
    request,
  }) => {
    await page.goto('/');
    await expect(page.getByText('All engines ready')).toBeVisible({ timeout: 15_000 });

    await page.getByRole('link', { name: 'Inspect', exact: true }).click();
    const fileInput = page.getByLabel('Select media file to inspect');
    await fileInput.setInputFiles(aiPng);

    await expect(page.getByText('AI generated', { exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText('Unsigned (editable by anyone)')).toBeVisible();
    await expect(page.getByLabel('Live processing log')).toBeVisible();

    const url = new URL(page.url());
    const jobId = url.searchParams.get('jobId');
    expect(jobId).toBeTruthy();

    const reportResp = await request.get(`/api/jobs/${jobId}/report`);
    expect(reportResp.ok()).toBe(true);
    const reportJson = await reportResp.json();
    expect(reportJson.verdict).toBe('ai_generated');

    await page.getByRole('link', { name: 'History', exact: true }).click();
    await page.getByLabel('Search filename or SHA-256').fill('e2e_a1111');
    await expect(page.getByRole('link', { name: 'e2e_a1111.png', exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'Delete e2e_a1111.png' }).click();
    await expect(page.getByRole('dialog', { name: 'Confirm deletion' })).toBeVisible();
    await page.getByRole('button', { name: 'Confirm delete' }).click();
    await expect(page.getByRole('link', { name: 'e2e_a1111.png', exact: true })).not.toBeVisible();
  });

  test('Upload camera GPS -> Inspect -> Cleanup -> Verify -> Download', async ({
    page,
    request,
  }) => {
    await page.goto('/inspect');
    const fileInput = page.getByLabel('Select media file to inspect');
    await fileInput.setInputFiles(camJpg);

    await expect(page.getByText('No AI markers found', { exact: true })).toBeVisible({
      timeout: 15_000,
    });
    await expect(
      page
        .getByText(/No AI markers found\. This does not prove that the file is not AI-generated\./i)
        .first(),
    ).toBeVisible();

    await page.getByRole('button', { name: 'Clean selected metadata' }).click();
    await expect(page.getByRole('dialog', { name: 'Confirm privacy cleanup' })).toBeVisible();
    await page.getByRole('button', { name: 'Run verified cleanup' }).click();

    await expect(page.getByText(/Verified copy created/i)).toBeVisible({ timeout: 15_000 });
    const dlLink = page.getByRole('link', { name: 'Download cleaned file' });
    await expect(dlLink).toBeVisible();

    const href = await dlLink.getAttribute('href');
    expect(href).toBeTruthy();
    const dlResp = await request.get(href!);
    expect(dlResp.status()).toBe(200);
  });
});
