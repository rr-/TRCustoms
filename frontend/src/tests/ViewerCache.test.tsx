import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import type { UserDetails } from "src/services/UserService";
import { queryKeys } from "src/services/queryKeys";
import { useConfig } from "src/stores/config";
import { useUser } from "src/stores/user";
import { useViewerCache } from "src/utils/useViewerCache";
import { expect, test, vi } from "vitest";

test("login, staff changes and logout discard the previous viewer's catalogue", async () => {
  const config = vi
    .spyOn(useConfig.getState(), "refetchConfig")
    .mockResolvedValue(undefined);
  const client = new QueryClient();
  const key = queryKeys.levels.list({ page: 1 });
  client.setQueryData(key, "anonymous results");
  renderHook(useViewerCache, {
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
  expect(client.getQueryData(key)).toBe("anonymous results");
  act(() =>
    useUser.setState({ user: { id: 1, is_staff: false } as UserDetails }),
  );
  await waitFor(() => expect(client.getQueryData(key)).toBeUndefined());
  client.setQueryData(key, "author results");
  act(() =>
    useUser.setState({ user: { id: 1, is_staff: true } as UserDetails }),
  );
  await waitFor(() => expect(client.getQueryData(key)).toBeUndefined());
  client.setQueryData(key, "staff results");
  act(() => useUser.setState({ user: null }));
  await waitFor(() => expect(client.getQueryData(key)).toBeUndefined());
  expect(config).toHaveBeenCalledTimes(4);
});
