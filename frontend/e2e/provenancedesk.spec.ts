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

function makeFixtures(tmpDir: string): { aiPng: string; camJpg: string; sampleMp4: string } {
  const aiPng = path.join(tmpDir, 'e2e_a1111.png');
  const camJpg = path.join(tmpDir, 'e2e_camera_gps.jpg');
  const sampleMp4 = path.join(tmpDir, 'e2e_clip.mp4');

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

  execFileSync('ffmpeg', [
    '-y',
    '-f',
    'lavfi',
    '-i',
    'color=c=navy:s=160x120:d=1',
    '-pix_fmt',
    'yuv420p',
    sampleMp4,
  ]);

  return { aiPng, camJpg, sampleMp4 };
}

test.describe('MediaLens E2E workflows', () => {
  let tmpDir: string;
  let aiPng: string;
  let camJpg: string;
  let sampleMp4: string;

  test.beforeAll(() => {
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'medialens-e2e-'));
    ({ aiPng, camJpg, sampleMp4 } = makeFixtures(tmpDir));
  });

  test.afterAll(() => {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  test('Image Analyzer -> AI Detection -> Metadata CSV/JSON -> History -> Live Logs', async ({
    page,
    request,
  }) => {
    await page.goto('/');
    await expect(page.getByText('All engines ready')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('heading', { name: 'MediaLens Overview' })).toBeVisible();

    await page
      .getByLabel('Main navigation')
      .getByRole('link', { name: 'Image Analyzer', exact: true })
      .click();
    await page.getByLabel('Select media file to inspect').setInputFiles(aiPng);

    await expect(page.getByText('AI generated', { exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/64 × 64 \(1:1\)/)).toBeVisible();

    const url = new URL(page.url());
    const jobId = url.searchParams.get('jobId');
    expect(jobId).toBeTruthy();

    await page.goto(`/metadata?jobId=${jobId}`);
    await expect(page.getByRole('link', { name: 'Export CSV' })).toBeVisible();
    const csvResp = await request.get(`/api/jobs/${jobId}/report?format=csv`);
    expect(csvResp.ok()).toBe(true);

    await page.getByRole('link', { name: 'Live Logs', exact: true }).click();
    await expect(page.getByText(/MediaLens inspection pipeline started/i).first()).toBeVisible({
      timeout: 10_000,
    });

    await page.getByRole('link', { name: 'Processing History', exact: true }).click();
    await page.getByLabel('Search filename or SHA-256').fill('e2e_a1111');
    await expect(page.getByRole('link', { name: 'e2e_a1111.png', exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'Delete e2e_a1111.png' }).click();
    await expect(page.getByRole('dialog', { name: 'Confirm deletion' })).toBeVisible();
    await page.getByRole('button', { name: 'Confirm delete' }).click();
    await expect(page.getByRole('link', { name: 'e2e_a1111.png', exact: true })).not.toBeVisible();
  });

  test('Video Analyzer timeline & Privacy Cleanup workflow', async ({ page, request }) => {
    await page.goto('/video-analyzer');
    await page.getByLabel('Select media file to inspect').setInputFiles(sampleMp4);
    await expect(page.getByText(/Sampled Timeline/i)).toBeVisible({ timeout: 20_000 });

    await page.getByRole('link', { name: 'Privacy Cleanup', exact: true }).click();
    await page.getByLabel('Select media file to inspect').setInputFiles(camJpg);

    await expect(page.getByText('GPS:GPSLatitude', { exact: true })).toBeVisible({ timeout: 15_000 });
    await page.getByRole('button', { name: 'Clean selected metadata' }).click();
    await page.getByRole('button', { name: 'Run verified cleanup' }).click();

    await expect(page.getByText(/Verified copy created/i)).toBeVisible({ timeout: 15_000 });
    const dlLink = page.getByRole('link', { name: 'Download cleaned file' });
    const href = await dlLink.getAttribute('href');
    expect(href).toBeTruthy();
    const dlResp = await request.get(href!);
    expect(dlResp.status()).toBe(200);
  });

  test('Batch Processing multi-file upload', async ({ page }) => {
    await page.goto('/batch');
    await page.getByLabel('Select media file to inspect').setInputFiles([aiPng, camJpg]);
    await expect(page.getByText(/2\/2 completed/i)).toBeVisible({ timeout: 20_000 });
  });
});
