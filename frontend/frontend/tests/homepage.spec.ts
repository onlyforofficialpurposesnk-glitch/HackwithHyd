import { test, expect } from '@playwright/test';

test('FeedbackIQ homepage loads successfully', async ({ page }) => {
  await page.goto('/');

  await expect(page).toHaveTitle(/FeedbackIQ/i);
  await expect(page.locator('body')).toBeVisible();
});
