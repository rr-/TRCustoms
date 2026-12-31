import { screen } from "@testing-library/react";
import { UserSidebar } from "src/components/pages/UserPage/UserSidebar";
import { MessageService } from "src/services/MessageService";
import type { UserDetails } from "src/services/UserService";
import { useConfig } from "src/stores/config";
import { renderRoute } from "src/tests/renderRoute";
import { expect, test, vi } from "vitest";

test("profiles offer messaging without site-wide-looking block controls", () => {
  useConfig.setState((state) => ({
    config: {
      ...state.config,
      features: { ...state.config.features, messages: true },
    },
  }));
  const settings = vi.spyOn(MessageService, "getSettings");
  const user = {
    id: 2,
    username: "alice",
    picture: null,
    is_active: true,
    can_message: true,
    awards: [],
  } as unknown as UserDetails;
  renderRoute(<UserSidebar user={user} />, {
    path: "/users/:userId",
    entry: "/users/2",
    user: { id: 1, username: "tester", permissions: [] },
  });
  expect(screen.getByRole("link", { name: "Send message" })).toHaveAttribute(
    "href",
    "/users/2/message",
  );
  expect(screen.queryByText(/^Block$/)).not.toBeInTheDocument();
  expect(screen.queryByText(/^Unblock$/)).not.toBeInTheDocument();
  expect(settings).not.toHaveBeenCalled();
});
