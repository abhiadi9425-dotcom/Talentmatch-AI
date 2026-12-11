import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

const username = process.env.TALENTMATCH_BROWSER_TEST_USERNAME
const password = process.env.TALENTMATCH_BROWSER_TEST_PASSWORD
const headers = { 'X-TalentMatch-Request': '1' }
const documents = {
  resume_text: 'Built Python and FastAPI services backed by PostgreSQL.',
  job_description: 'Seeking experience with Python, FastAPI and PostgreSQL.',
}

async function saveReview(request, selection, reviewNote) {
  const preview = await request.post('/api/matches/preview', { data: documents })
  expect(preview.status()).toBe(200)
  const review = await request.post('/api/reviews', {
    headers,
    data: {
      ...documents,
      ...selection,
      review_id: randomUUID(),
      review_note: reviewNote,
      confirmed: true,
      preview: await preview.json(),
    },
  })
  expect(review.status()).toBe(200)
  return review.json()
}

test.beforeEach(async ({ page }) => {
  const signIn = await page.request.post('/api/auth/sign-in', {
    headers,
    data: { username, password },
  })
  expect(signIn.status()).toBe(200)
})

test('tracks a candidate through hiring stages and reuses the application from a second review', async ({ page }) => {
  const candidateName = 'Synthetic Application Candidate'
  const first = await saveReview(page.request, {
    candidate_name: candidateName,
    job_title: 'Synthetic API Engineer',
  }, 'Initial synthetic review')
  const records = page.getByRole('listitem').filter({
    has: page.getByRole('heading', { name: new RegExp(candidateName) }),
  })
  const history = page.locator('.application-history li')
  const pipeline = page.getByRole('region', { name: 'Hiring pipeline' })
  const count = stage => pipeline.locator('dl > div').filter({
    has: page.getByText(stage, { exact: true }),
  }).locator('dd')

  await page.goto('/')
  await page.getByRole('button', { name: 'Recruiter dashboard' }).click()
  await expect(count('Applied')).toHaveText('0')
  await expect(count('Rejected')).toHaveText('0')
  await records.getByRole('button', { name: 'View review' }).click()
  await records.getByRole('button', { name: 'Track application' }).click()
  await expect(page.getByText('Current stage Applied')).toBeVisible()
  await expect(count('Applied')).toHaveText('1')

  const note = 'Synthetic screening complete.'
  const noteField = page.getByRole('textbox', { name: 'Stage change note (optional)' })
  const hiringStage = page.getByRole('combobox', { name: 'Hiring stage', exact: true })
  const saveStage = page.getByRole('button', { name: 'Save stage' })
  await hiringStage.selectOption({ label: 'Screening' })
  await noteField.fill(note)
  await saveStage.click()
  await expect(page.getByText('Current stage Screening')).toBeVisible()
  await expect(count('Applied')).toHaveText('0')
  await expect(count('Screening')).toHaveText('1')
  await expect(noteField).toHaveValue('')
  await hiringStage.selectOption({ label: 'Interview' })
  await saveStage.click()
  await expect(page.getByText('Current stage Interview')).toBeVisible()
  await expect(count('Screening')).toHaveText('0')
  await expect(count('Interview')).toHaveText('1')
  await expect(history.nth(1).getByText(note)).toBeVisible()
  await expect(history.first()).not.toContainText(note)
  await expect(history.locator('strong')).toHaveText(['Interview', 'Screening', 'Applied'])
  await expect(history.filter({ hasText: username })).toHaveCount(3)
  await expect(history.locator('time[datetime]')).toHaveCount(3)

  const latest = await saveReview(page.request, {
    candidate_id: first.candidate_id,
    job_id: first.job_id,
  }, 'Second synthetic review for the same pair')
  expect(latest.review_id).not.toBe(first.review_id)

  await page.getByRole('button', { name: 'Reviewed matches' }).click()
  await expect(records).toHaveCount(2)
  // Reviews are newest first. Check the note before tracking from the second review.
  const newestReview = records.first()
  await newestReview.getByRole('button', { name: 'View review' }).click()
  await expect(newestReview.getByText(latest.review_note)).toBeVisible()
  await newestReview.getByRole('button', { name: 'Track application' }).click()
  await expect(page.getByText('Current stage Interview')).toBeVisible()
  await expect(history.locator('strong')).toHaveText(['Interview', 'Screening', 'Applied'])

  await page.getByRole('button', { name: 'Back to applications' }).click()
  await expect(records).toHaveCount(1)
  const filter = page.getByRole('combobox', { name: 'Filter by hiring stage' })
  await filter.selectOption({ label: 'Applied' })
  await expect(page.getByText('No saved applications found.')).toBeVisible()
  await expect(count('Interview')).toHaveText('1')
  await filter.selectOption({ label: 'Interview' })
  await records.getByRole('button', { name: 'View application' }).click()
  await expect(history.locator('strong')).toHaveText(['Interview', 'Screening', 'Applied'])
  await expect(history.nth(1).getByText(note)).toBeVisible()
})


test('searches by candidate or job and applies the stage filter to the same results', async ({ page }) => {
  const suffix = randomUUID().slice(0, 8)
  const candidateName = `Synthetic Rowan ${suffix}`
  const jobTitle = `Platform Engineer ${suffix}`
  const otherCandidate = `Synthetic Morgan ${suffix}`
  const unrelated = { candidate_name: 'Synthetic Sam', job_title: 'Data Engineer' }
  for (const [selection, stage] of [
    [{ candidate_name: candidateName, job_title: jobTitle }, 'screening'],
    [{ candidate_name: otherCandidate, job_title: jobTitle }, 'rejected'],
    [unrelated, 'screening'],
  ]) {
    const review = await saveReview(page.request, selection, 'Synthetic search fixture')
    const tracking = await page.request.post(`/api/dashboard/applications/from-review/${review.review_id}`, { headers })
    expect(tracking.status()).toBe(200)
    const application = await tracking.json()
    const updated = await page.request.patch(`/api/dashboard/applications/${application.id}/stage`, {
      headers,
      data: { stage, expected_revision: application.revision },
    })
    expect(updated.status()).toBe(200)
  }

  await page.goto('/')
  await page.getByRole('button', { name: 'Recruiter dashboard' }).click()
  await page.getByRole('button', { name: 'Applications', exact: true }).click()
  const search = page.getByRole('searchbox', { name: 'Search by candidate name or job title' })
  const stage = page.getByRole('combobox', { name: 'Filter by hiring stage' })
  const results = page.locator('.saved-records h3')

  await search.fill(`  ROWAN ${suffix}  `)
  await search.press('Enter')
  await expect(results).toHaveText([`${candidateName} · ${jobTitle}`])
  await search.fill(jobTitle)
  await page.getByRole('button', { name: 'Search applications' }).click()
  await expect(results).toHaveText([`${otherCandidate} · ${jobTitle}`, `${candidateName} · ${jobTitle}`])

  await stage.selectOption('screening')
  await expect(results).toHaveText([`${candidateName} · ${jobTitle}`])
  await stage.selectOption('interview')
  await expect(page.getByText('No applications match your search.')).toBeVisible()
  await stage.selectOption('screening')
  await page.getByRole('button', { name: 'View application' }).click()
  await expect(page.getByText('Current stage Screening')).toBeVisible()
  await page.getByRole('button', { name: 'Back to applications' }).click()
  await expect(search).toHaveValue(jobTitle)
  await expect(stage).toHaveValue('screening')
  await expect(results).toHaveText([`${candidateName} · ${jobTitle}`])

  await search.clear()
  await search.press('Enter')
  await expect(results).toHaveText([
    `${unrelated.candidate_name} · ${unrelated.job_title}`,
    `${candidateName} · ${jobTitle}`,
  ])
  await expect(stage).toHaveValue('screening')
})
