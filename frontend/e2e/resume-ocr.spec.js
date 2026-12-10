import { execFileSync } from 'node:child_process'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

let fixtureDirectory
const backend = new URL('../../backend/', import.meta.url)

test.beforeAll(async () => {
  fixtureDirectory = await mkdtemp(join(tmpdir(), 'talentmatch-ocr-'))
  execFileSync(fileURLToPath(new URL('.venv/bin/python', backend)), [
    fileURLToPath(new URL('tests/pdf_fixtures.py', backend)),
    fixtureDirectory,
  ])
})

test.afterAll(async () => {
  if (fixtureDirectory) await rm(fixtureDirectory, { recursive: true, force: true })
})

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('API online', { exact: true })).toBeVisible()
})

async function uploadPDF(page, filename) {
  await page.getByLabel('Upload a synthetic resume PDF').setInputFiles(join(fixtureDirectory, filename))
}

test('matches an image-only resume and lets the reviewer correct the OCR text', async ({ page }) => {
  await uploadPDF(page, 'scanned-resume.pdf')
  await expect(page.getByText(/Processed 1 page\. OCR read 1 page\./)).toBeVisible()
  const resume = page.getByRole('textbox', { name: 'Synthetic resume', exact: true })
  await expect(resume).toHaveValue(/Built Python services with FastAPI and PostgreSQL/)
  await page.getByRole('textbox', { name: 'Synthetic job description' }).fill('Python, FastAPI, PostgreSQL, Docker.')
  await page.getByRole('button', { name: 'Compare documents' }).click()

  const result = page.getByRole('region', { name: 'Match result' })
  const skill = name => result.getByRole('listitem').filter({
    has: page.locator('strong').filter({ hasText: new RegExp(`^${name}$`) }),
  })
  await expect(result.getByRole('heading', { name: '75% skill coverage' })).toBeVisible()
  await expect(skill('FastAPI')).toContainText('Direct match')
  await expect(skill('Docker')).toContainText('No qualifying evidence')

  await resume.fill('Built Python services using PostgreSQL.')
  await expect(result).toHaveCount(0)
  await page.getByRole('button', { name: 'Compare documents' }).click()
  await expect(result.getByRole('heading', { name: '50% skill coverage' })).toBeVisible()
  await expect(skill('FastAPI')).toContainText('No qualifying evidence')
})

test('keeps mixed PDF pages in order and reports a blank page', async ({ page }) => {
  await uploadPDF(page, 'mixed-resume.pdf')
  await expect(page.getByText(/Processed 3 pages\. OCR read 1 page\. Unreadable pages: 3\./)).toBeVisible()
  const resume = page.getByRole('textbox', { name: 'Synthetic resume', exact: true })
  await expect(resume).toHaveValue(/Native resume page - Python[\s\S]*Scanned resume page[\s\S]*FastAPI.*PostgreSQL/)
})

test('explains a blank scan and keeps the existing resume draft', async ({ page }) => {
  const resume = page.getByRole('textbox', { name: 'Synthetic resume', exact: true })
  await resume.fill('Synthetic draft using Python.')
  await uploadPDF(page, 'blank-scan.pdf')
  await expect(page.getByRole('alert')).toHaveText('No readable text found. Try a clearer scan or paste the resume text.')
  await expect(resume).toHaveValue('Synthetic draft using Python.')
  await expect(page.getByRole('button', { name: 'Compare documents' })).toBeEnabled()
})
