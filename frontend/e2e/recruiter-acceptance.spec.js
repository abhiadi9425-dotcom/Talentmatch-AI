import { expect, test } from '@playwright/test'

test('signs in, saves and reuses records, and reopens a saved explanation', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('API online')).toBeVisible()
  await page.getByRole('button', { name: 'Recruiter dashboard' }).click()
  await expect(page.getByRole('heading', { name: 'Recruiter sign-in' })).toBeVisible()
  await page.getByLabel('Username').fill(process.env.TALENTMATCH_BROWSER_TEST_USERNAME)
  await page.getByLabel('Password', { exact: true }).fill(process.env.TALENTMATCH_BROWSER_TEST_PASSWORD)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Recruiter dashboard' })).toBeVisible()
  await page.getByRole('button', { name: 'Match preview' }).click()

  const candidate = 'Synthetic Acceptance Candidate'
  const job = 'Synthetic Acceptance Engineer'
  const firstNote = 'Synthetic acceptance review saved.'
  const secondNote = 'Synthetic acceptance review reused both records.'

  await page.getByRole('button', { name: 'Compare documents' }).click()
  const preview = page.getByRole('region', { name: 'Match result' })
  await expect(preview.getByRole('heading', { name: '75% skill coverage' })).toBeVisible()
  await expect(preview.getByText('Learning only')).toBeVisible()
  await page.getByLabel('Synthetic candidate name').fill(candidate)
  await page.getByLabel('Job title', { exact: true }).fill(job)
  await page.getByLabel('Review note (optional)').fill(firstNote)
  await page.getByRole('checkbox', { name: /I reviewed the score/ }).check()
  await page.getByRole('button', { name: 'Save reviewed match' }).click()
  await expect(page.getByText(`Saved review for ${candidate} and ${job}.`)).toBeVisible()

  await page.getByRole('button', { name: 'Choose saved candidate' }).click()
  await page.getByLabel('Search saved candidate names').fill(candidate)
  await page.getByRole('button', { name: new RegExp(candidate) }).click()
  await page.getByRole('button', { name: 'Choose saved job' }).click()
  await page.getByLabel('Search saved job titles').fill(job)
  await page.getByRole('button', { name: new RegExp(job) }).click()
  await page.getByRole('button', { name: 'Compare documents' }).click()
  await page.getByLabel('Review note (optional)').fill(secondNote)
  await page.getByRole('checkbox', { name: /I reviewed the score/ }).check()
  await page.getByRole('button', { name: 'Save reviewed match' }).click()
  await expect(page.getByText(`Saved review for ${candidate} and ${job}.`)).toBeVisible()

  await page.reload()
  await page.getByRole('button', { name: 'Recruiter dashboard' }).click()
  const reviews = page.getByRole('listitem').filter({
    has: page.getByRole('heading', { name: `${candidate} · ${job}` }),
  })
  await expect(reviews).toHaveCount(2)
  await reviews.first().getByRole('button', { name: 'View review' }).click()
  await expect(reviews.first().getByText(secondNote)).toBeVisible()
  await reviews.last().getByRole('button', { name: 'View review' }).click()
  await expect(reviews.last().getByText(firstNote)).toBeVisible()
  await expect(reviews.last().getByText('contextual-v1')).toBeVisible()
  await expect(reviews.last().getByRole('heading', { name: '75% skill coverage' })).toBeVisible()

  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Recruiter sign-in' })).toBeVisible()
  await expect(reviews).toHaveCount(0)
})
