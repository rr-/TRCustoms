import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { SettingsPage } from "src/components/pages/SettingsPage";
import { ConfigService } from "src/services/ConfigService";
import { StorageService } from "src/services/StorageService";
import type { UserDetails } from "src/services/UserService";
import { createAuthFetch } from "src/services/authFetch";
import { queryKeys } from "src/services/queryKeys";
import { defaultConfig, useConfig } from "src/stores/config";
import { useSettings } from "src/stores/settings";
import { useUser } from "src/stores/user";
import { afterEach, expect, test, vi } from "vitest";

afterEach(() => StorageService.removeItem("hideCreativeAi"));

test("the setting persists and clears cached catalogue data when changed", async () => {
  vi.spyOn(ConfigService, "getConfig").mockResolvedValue(defaultConfig);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const key = queryKeys.levels.list({ page: 1 });
  client.setQueryData(key, { results: [{ has_creative_ai: true }] });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const checkbox = screen.getByRole("checkbox", {
    name: "Hide levels with Creative AI Use",
  });
  expect(checkbox).not.toBeChecked();
  await userEvent.click(checkbox);
  await waitFor(() => expect(client.getQueryData(key)).toBeUndefined());
  expect(useSettings.getState().hideCreativeAi).toBe(true);
  expect(StorageService.getItem("hideCreativeAi")).toBe("true");
  expect(ConfigService.getConfig).toHaveBeenCalledTimes(1);
  await userEvent.click(checkbox);
  expect(useSettings.getState().hideCreativeAi).toBe(false);
  expect(StorageService.getItem("hideCreativeAi")).toBe("false");
});

test("read requests use the current preference while writes remain unchanged", async () => {
  const seen: Array<string | null> = [];
  const fetchMock = vi.fn(async (_input, init) => {
    seen.push(new Headers(init?.headers).get("X-Hide-Creative-AI"));
    return new Response("{}", { status: 200 });
  }) as unknown as typeof fetch;
  const request = createAuthFetch(
    {
      getAccessToken: () => null,
      getNewAccessToken: async () => "token",
      logout: () => {},
    },
    fetchMock,
    () => useSettings.getState().hideCreativeAi,
  );
  await request("https://example.test/api/levels/");
  useSettings.getState().setHideCreativeAi(true);
  await request("https://example.test/api/levels/");
  await request("https://example.test/api/config/");
  await request("https://example.test/api/levels/1/", {
    method: "PATCH",
    body: "{}",
  });
  useSettings.getState().setHideCreativeAi(false);
  await request("https://example.test/api/levels/random/");
  expect(seen).toEqual([null, "1", "1", null, null]);
});

test.each([true, false])(
  "a late config response cannot restore old viewer statistics (preference changed: %s)",
  async (changePreference) => {
    let finish: (config: typeof defaultConfig) => void = () => {};
    const old = new Promise<typeof defaultConfig>((resolve) => {
      finish = resolve;
    });
    const filtered = {
      ...defaultConfig,
      stats: { ...defaultConfig.stats, total_levels: 1 },
    };
    vi.spyOn(ConfigService, "getConfig")
      .mockReturnValueOnce(old)
      .mockResolvedValueOnce(filtered);
    const pending = useConfig.getState().refetchConfig();
    if (changePreference) useSettings.getState().setHideCreativeAi(true);
    await useConfig.getState().refetchConfig();
    finish({
      ...defaultConfig,
      stats: { ...defaultConfig.stats, total_levels: 2 },
    });
    await pending;
    expect(useConfig.getState().config.stats.total_levels).toBe(1);
  },
);

test("staff see a disabled AI preference without losing the saved setting", () => {
  useSettings.setState({ hideCreativeAi: true });
  useUser.setState({ user: { id: 1, is_staff: true } as UserDetails });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const checkbox = screen.getByRole("checkbox", {
    name: "Hide levels with Creative AI Use",
  });
  expect(checkbox).toBeDisabled();
  expect(checkbox).not.toBeChecked();
  expect(
    screen.getByText("Staff always see levels with Creative AI Use."),
  ).toBeInTheDocument();
  expect(useSettings.getState().hideCreativeAi).toBe(true);
});
