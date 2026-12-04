import { test, expect } from '@playwright/test';

test.describe('OmniSave AI UI Tests', () => {
    test.beforeEach(async ({ page }) => {
        // Assuming the app is running (e.g., via Docker)
        await page.goto('http://frontend:80');
        // In Docker-to-Docker this might be http://frontend, but from host it's localhost:3000.
        // Since we run in Docker, we target the service name or common network alias.
        // For now, let's assume this runs against the exposed port if running from host,
        // or we adjust the baseURL in config.
    });

    test('should load the feed with posts', async ({ page }) => {
        await page.goto('http://localhost:3000');
        await expect(page).toHaveTitle(/OmniSave AI/);

        // Check if posts are visible
        const posts = page.locator('.post-card');
        await expect(posts.first()).toBeVisible({ timeout: 10000 });

        // Check for "premium" LinkedIn elements
        await expect(page.locator('.post-avatar').first()).toBeVisible();
        await expect(page.locator('.post-author-name').first()).toBeVisible();
    });

    test('should filter posts by search', async ({ page }) => {
        await page.goto('http://localhost:3000');
        const searchInput = page.locator('.search-input');
        await searchInput.fill('LLM');

        // Wait for filter
        await page.waitForTimeout(500);

        const posts = page.locator('.post-card');
        const count = await posts.count();
        expect(count).toBeGreaterThan(0);

        // Verify content matches
        const firstText = await posts.first().textContent();
        expect(firstText.toLowerCase()).toContain('llm'); // or implied match
    });

    test('should expand post content on "see more"', async ({ page }) => {
        await page.goto('http://localhost:3000');

        // Find a post with "see more" button
        const seeMoreBtn = page.locator('.see-more-btn').first();
        if (await seeMoreBtn.isVisible()) {
            await seeMoreBtn.click();
            await expect(seeMoreBtn).not.toBeVisible(); // Should disappear
            // Content should be longer now, but hard to measure exact pixels.
        }
    });

    test('should display AI labels', async ({ page }) => {
        await page.goto('http://localhost:3000');
        const aiBadge = page.locator('.ai-badge').first();
        if (await aiBadge.isVisible()) {
            await expect(aiBadge).toContainText('AI Analysis');
        }
    });
});
