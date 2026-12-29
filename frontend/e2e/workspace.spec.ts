import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
async function login(page: Page, role = "owner") {
  await page.goto("/");
  await page.getByLabel("Демо-роль").selectOption(role);
  await button(page, "Войти в демо").click();
  await expect(button(page, "Войти в демо")).toHaveCount(0);
  await expect(page.getByText("Rentora", { exact: true }).first()).toBeVisible();
}

test("owner creates a client, equipment and order, then reserves, assigns, issues, returns and syncs", async ({
  page,
}) => {
  const suffix = randomUUID().slice(0, 8);
  await login(page);
  await page.goto("/customers/new");
  const dialog = page.getByRole("dialog");
  await dialog.locator('[name="name"]').fill("Клиент " + suffix);
  await dialog.locator('[name="email"]').fill("qa-" + suffix + "@example.com");
  await button(page, "Создать клиента").click();
  await expect(page).toHaveURL(/customers\/[a-f0-9-]{36}$/);
  const customer = new URL(page.url()).pathname.split("/").pop();
  await page.goto("/equipment/new");
  for (const [field, value] of Object.entries({
    name: "Насос " + suffix,
    sku: "QA-" + suffix,
    category: "Насосы",
    daily_rate: "1250",
  })) {
    await dialog.locator('[name="' + field + '"]').fill(value);
  }
  await button(page, "Добавить оборудование").click();
  await expect(page).toHaveURL(/equipment\/[a-f0-9-]{36}$/);
  const equipment = new URL(page.url()).pathname.split("/").pop();
  await page.goto("/orders/new?customer_id=" + customer + "&equipment_id=" + equipment);
  await expect(page.getByRole("combobox", { name: "Позиция 1" })).toContainText(suffix);
  await button(page, "Создать заказ").click();
  await expect(page).toHaveURL(/orders\/[a-f0-9-]{36}$/);
  const id = page.url().split("/").pop();
  await expect(page.getByText("История статусов")).toBeVisible();
  const advance = async (label: string) => {
    const primary = button(page, label);
    if (label === "Выдать" && !(await primary.isVisible())) {
      await button(page, "Действия с заказом").click();
      await page.getByRole("menuitem", { name: label, exact: true }).click();
    } else await primary.click();
    if (label === "Назначить исполнителя") await dialog.getByRole("combobox").selectOption({ index: 1 });
    await dialog.getByRole("button", { name: "Подтвердить", exact: true }).click();
    await expect(dialog).toHaveCount(0);
  };
  await advance("Подтвердить заказ");
  const path = "/api/v1/reservations?equipment_id=" + equipment;
  const reservations = await page.request.get(path);
  expect(await reservations.json()).toMatchObject([{ order_id: id, status: "reserved", quantity: 1 }]);
  for (const label of [
    "Назначить исполнителя",
    "Начать подготовку",
    "Готов к выдаче",
    "Выдать",
    "Принять возврат",
    "Завершить заказ",
  ])
    await advance(label);
  await expect(page.getByText("Завершён", { exact: true }).first()).toBeVisible();
  expect(await (await page.request.get(path)).json()).toMatchObject([
    { order_id: id, status: "returned", returned: 1 },
  ]);
  await button(page, "Синхронизировать").click();
  await dialog.getByRole("button", { name: "Синхронизировать" }).click();
  await expect(dialog).toHaveCount(0);
  const deals = await page.request.get("/api/v1/integrations/crm/deals");
  expect((await deals.json()).items).toContainEqual(
    expect.objectContaining({ order_id: id, provider: "local" }),
  );
});

test("employee cannot open reports even with a direct URL", async ({ page }) => {
  await login(page, "employee");
  await page.goto("/analytics");
  await expect(page.getByText("Страница недоступна")).toBeVisible();
  expect((await page.request.get("/api/v1/analytics")).status()).toBe(403);
});

test("receives an inquiry using the local rule engine and exports the report", async ({ page }) => {
  await login(page);
  await page.goto("/leads");
  await button(page, "Новое обращение").click();
  const dialog = page.getByRole("dialog");
  await dialog
    .locator("textarea")
    .fill("Нужно три генератора на пять дней с доставкой в пятницу. Бюджет до 50 тысяч рублей");
  const response = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/leads") && r.request().method() === "POST",
  );
  await button(page, "Разобрать обращение").click();
  expect(await (await response).json()).toMatchObject({
    provider: "local",
    extraction: { rental_days: 5, items: [{ quantity: 3 }] },
  });
  await expect(page.getByText("Что уточнить")).toBeVisible();
  await page.goto("/analytics");
  await button(page, "Экспорт").click();
  const file = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: /Excel/ }).click();
  expect((await file).suggestedFilename()).toBe("analytics.xlsx");
});

test("Excel validation separates invalid rows into a downloadable workbook", async ({ page }) => {
  await login(page);
  await page.goto("/imports");
  const preview = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/imports/preview") && r.request().method() === "POST",
  );
  await page.locator('input[type="file"]').setInputFiles("../examples/customers_errors.xlsx");
  const { id, duplicate_id } = await (await preview).json();
  await button(page, "Проверить строки").click();
  await expect(page.getByRole("heading", { name: "Проблемные строки" })).toBeVisible();
  const file = page.waitForEvent("download");
  await button(page, "Скачать ошибки").click();
  expect((await file).suggestedFilename()).toBe("import-errors.xlsx");
  // Repeat runs on the same demo should not import identical workbooks a second time.
  if (duplicate_id) {
    await expect(page.getByText("Лист уже импортирован.")).toBeVisible();
    await expect(button(page, "Подтвердить импорт")).toHaveCount(0);
  } else {
    await button(page, "Подтвердить импорт").click();
    await button(page, "Запустить импорт").click();
    await expect(page.getByText("Создано", { exact: true })).toBeVisible({ timeout: 30000 });
  }
  const persisted = await page.request.get("/api/v1/imports/" + (duplicate_id || id));
  const job = await persisted.json();
  expect(job.status).toBe("completed");
  expect(job.created).toBeGreaterThan(0);
  expect(job.invalid).toBeGreaterThan(0);
});

test("theme persists and the mobile menu stays within the viewport", async ({ page }) => {
  await login(page);
  await button(page, "Сменить тему").first().click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/orders");
  await button(page, "Открыть меню").click();
  await expect(page.getByRole("link", { name: "Клиенты", exact: true }).first()).toBeVisible();
  await expect(page.locator("html")).toHaveClass(/dark/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
