import { expect, test, type Page } from '@playwright/test'
import { mockFacility } from './fixtures'

const screens = [
  { width: 1440, height: 768 },
  { width: 1024, height: 768 },
  { width: 844, height: 390 },
  { width: 768, height: 1024 },
  { width: 561, height: 800 },
  { width: 560, height: 800 },
  { width: 468, height: 800 },
  { width: 440, height: 800 },
  { width: 375, height: 812 },
  { width: 320, height: 568 },
]

async function expectFormPresented(page: Page) {
  const plate = page.getByRole('textbox', { name: 'License Plate', exact: true })
  // These assertions MUST precede fill/focus/scroll actions on the form.
  await expect(plate).toBeFocused()
  await expect(plate).toBeInViewport({ ratio: 1 })
  const visibility = await plate.evaluate((input) => {
    const form = input.closest('form')!
    const title = form.querySelector('h3')!.getBoundingClientRect()
    const rect = input.getBoundingClientRect()
    const header = document.querySelector('.top-nav')!.getBoundingClientRect()
    const hit = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2)
    return {
      titleBelowHeader: title.top >= header.bottom,
      inputBelowHeader: rect.top >= header.bottom,
      unobscured: hit === input,
    }
  })
  expect(visibility).toEqual({
    titleBelowHeader: true, inputBelowHeader: true, unobscured: true,
  })
}

for (const viewport of screens) {
  test.describe(`${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport })

    test('new reservation is presented before filling, including repeated opens', async ({ page }) => {
      const verify = await mockFacility(page)
      await page.goto('/reservations')
      await expect(page.locator('.reservations__request')).toHaveCount(16)
      await expect(page.locator('form.reservations__form')).toHaveCount(0)
      const open = page.getByRole('button', { name: 'New Reservation', exact: true })
      await open.click()
      await expectFormPresented(page)

      // Return to the button without closing the existing form.
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))
      await open.click()
      await expectFormPresented(page)

      // Normal live data refreshes must not steal focus or scroll while typing.
      const end = page.getByLabel('End Time', { exact: true })
      await end.focus()
      await page.waitForResponse((response) =>
        response.url().endsWith('/reservation-requests')
        && response.request().method() === 'GET',
      )
      await page.evaluate(() => new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      ))
      await expect(end).toBeFocused()
      await page.getByRole('button', { name: 'Close reservation form' }).click()
      await expect(page.locator('form.reservations__form')).toHaveCount(0)
      verify()
    })

    for (const role of ['admin', 'employee'] as const) {
      test(`${role} header fits and logout is fully clickable`, async ({ page }) => {
        const verify = await mockFacility(page, role)
        await page.goto('/reservations')
        await expect(page.locator('.reservations__request')).toHaveCount(16)
        const logout = page.locator('.top-nav').getByRole('button', { name: 'Log out', exact: true })
        await expect(logout).toBeInViewport({ ratio: 1 })
        const dimensions = await page.evaluate(() => {
          const button = document.querySelector('.top-nav__logout')!.getBoundingClientRect()
          return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            left: button.left,
            right: button.right,
            width: document.documentElement.clientWidth,
          }
        })
        expect(dimensions.overflow).toBeLessThanOrEqual(1)
        expect(dimensions.left).toBeGreaterThanOrEqual(0)
        expect(dimensions.right).toBeLessThanOrEqual(dimensions.width)
        await logout.click()
        await expect(page).toHaveURL(/\/login$/)
        verify()
      })
    }
  })
}
