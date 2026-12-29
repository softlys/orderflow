import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { credentialsSchema } from "@/features/auth";
import { DataTable, Pagination } from "@/components/table";
import { ApiError, errorText, queryString } from "@/lib/api";
import { shiftDay, isoDay, toUtc, dateTimeInput, money } from "@/lib/format";
import { routeAllowed, navigation } from "@/lib/navigation";
import type { Me } from "@/lib/types";
import { LocaleProvider } from "@/lib/i18n";
const { set } = vi.hoisted(() => ({ set: vi.fn() }));
vi.mock("@/lib/hooks", () => ({
  useFilters: () => ({
    get: (name: string, fallback: string) => (name === "sort" ? "name" : fallback),
    set,
  }),
}));
const en = (_: string, text: string) => text;
describe("Workspace boundaries", () => {
  it("rejects malformed registration and preserves password whitespace", () => {
    const data = {
      name: "  QA ",
      organization: "Rentora",
      email: "sample@example.com",
      password: "  space test  ",
    };
    const schema = credentialsSchema("register", en);
    expect(schema.parse(data)).toEqual({ ...data, name: "QA" });
    for (const changes of [
      { name: " " },
      { organization: "" },
      { email: "missing-domain" },
      { password: "short" },
    ])
      expect(schema.safeParse({ ...data, ...changes }).success).toBe(false);
  });
  it("allows password recovery with an email but no password", () => {
    const account = { email: "demo@example.com" };
    expect(credentialsSchema("forgot", en).safeParse(account).success).toBe(true);
    expect(credentialsSchema("login", en).safeParse(account).success).toBe(false);
  });
  it("keeps false, zero and Cyrillic in query strings without empty values", () => {
    const q = new URLSearchParams(
      queryString({ q: "Тест & +", archived: false, cost: 0, tag: null, other: "" }),
    );
    expect(Object.fromEntries(q)).toEqual({ q: "Тест & +", archived: "false", cost: "0" });
  });
  it("keeps server internals out of client messages", () => {
    expect(errorText(new ApiError(500, { error: { message: "database secret" } }), en)).not.toContain(
      "secret",
    );
    expect(errorText(new ApiError(409, { error: { code: "org_changed" } }), en)).toContain(
      "another tab",
    );
    expect(errorText(new ApiError(403, {}), en)).toContain("permission");
  });
  it("limits navigation for field employees and invalid IDs", () => {
    const me = { role: "employee", permissions: ["orders.read", "tasks.read"], demo: false } as Me;
    const links = navigation(me, en)
      .flatMap((group) => group.items)
      .filter((i) => i.visible)
      .map((i) => i.key);
    expect(links).toContain("orders");
    for (const key of ["audit", "analytics", "crm", "imports", "customers"])
      expect(links).not.toContain(key);
    expect(routeAllowed("orders", "new", me)).toBe(false);
    expect(routeAllowed("orders", "../../billing", me)).toBe(false);
    expect(routeAllowed("orders", "new", { ...me, role: "customer" })).toBe(true);
  });
  it("formats calendar days in organization time and rejects nonexistent hours", () => {
    expect(shiftDay("2028-02-28", 1)).toBe("2028-02-29");
    expect(isoDay("Europe/Moscow", new Date("2026-03-01T22:00Z"))).toBe("2026-03-02");
    const zone = "America/New_York";
    expect(() => toUtc("2026-03-08T02:30", zone, en)).toThrow(/does not exist/);
    expect(dateTimeInput(toUtc("2026-03-08T03:30", zone, en), zone)).toBe("2026-03-08T03:30");
    expect(money("123.45", "USD", "en-US")).toBe("$123.45");
  });
  it("selects visible rows by ID and requests sorting", () => {
    const selection = vi.fn();
    render(
      <DataTable
        caption="Клиенты"
        rows={[
          { id: "b", name: "Тест" },
          { id: "a", name: "Пример" },
        ]}
        onSelect={selection}
        columns={[{ id: "name", title: "Имя", sort: "name", render: (row) => row.name }]}
      />,
    );
    expect(screen.getByRole("table", { name: "Клиенты" })).toHaveTextContent("Пример");
    fireEvent.click(screen.getByLabelText("Выбрать страницу"));
    expect(selection).toHaveBeenCalledWith(["b", "a"]);
    fireEvent.click(screen.getByRole("button", { name: "Имя" }));
    expect(set).toHaveBeenCalledWith({ sort: "name", direction: "asc" });
  });
  it("uses the last page boundary and localizes the control", () => {
    const move = vi.fn();
    render(
      <LocaleProvider initial="en">
        <Pagination data={{ page: 3, page_size: 10, total: 21 }} onPage={move} />
      </LocaleProvider>,
    );
    expect(screen.getByLabelText("Next page")).toBeDisabled();
    fireEvent.click(screen.getByLabelText("Previous page"));
    expect(move).toHaveBeenCalledWith(2);
  });
});
