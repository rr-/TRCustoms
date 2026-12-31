import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { GlobalMessage } from "src/components/common/GlobalMessage";
import { StorageService } from "src/services/StorageService";
import { useConfig } from "src/stores/config";
import { afterEach, expect, test, vi } from "vitest";

const setMessage = (
  message: string | null,
  revision: string | null = "1:first",
) => {
  act(() =>
    useConfig.setState((state) => ({
      config: {
        ...state.config,
        global_message: message,
        global_message_revision: revision,
      },
    })),
  );
};
const renderMessage = () =>
  render(
    <MemoryRouter>
      <GlobalMessage />
    </MemoryRouter>,
  );

afterEach(() => StorageService.removeItem("dismissedGlobalMessage"));

test("does not render a dismissal link without a global message", () => {
  setMessage(null, null);
  renderMessage();
  expect(
    screen.queryByRole("region", { name: "Site announcement" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("link", { name: "Dismiss global message" }),
  ).not.toBeInTheDocument();
});

test("dismissal persists when the banner is mounted again", async () => {
  setMessage("Maintenance tonight");
  const { unmount } = renderMessage();
  expect(screen.getByText("Maintenance tonight")).toBeVisible();
  await userEvent.click(
    screen.getByRole("link", { name: "Dismiss global message" }),
  );
  expect(screen.queryByText("Maintenance tonight")).not.toBeInTheDocument();
  unmount();
  renderMessage();
  expect(screen.queryByText("Maintenance tonight")).not.toBeInTheDocument();
});

test("a changed message reappears after the current message was dismissed", async () => {
  setMessage("Maintenance tonight");
  renderMessage();
  await userEvent.click(
    screen.getByRole("link", { name: "Dismiss global message" }),
  );
  setMessage("Maintenance tomorrow", "1:updated");
  expect(screen.getByText("Maintenance tomorrow")).toBeVisible();
});

test("a replacement with identical text is a new announcement", async () => {
  setMessage("Welcome");
  renderMessage();
  await userEvent.click(
    screen.getByRole("link", { name: "Dismiss global message" }),
  );
  setMessage("Welcome", "2:new-message");
  expect(screen.getByText("Welcome")).toBeVisible();
});

test("text changes also work with an API that does not supply revisions", async () => {
  setMessage("Old notice", null);
  renderMessage();
  await userEvent.click(
    screen.getByRole("link", { name: "Dismiss global message" }),
  );
  setMessage("New notice", null);
  expect(screen.getByText("New notice")).toBeVisible();
});

test("the dismissal link works from the keyboard", async () => {
  setMessage("Notice");
  renderMessage();
  await userEvent.tab();
  expect(
    screen.getByRole("link", { name: "Dismiss global message" }),
  ).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(screen.queryByText("Notice")).not.toBeInTheDocument();
});

test("storage failures still allow dismissal for the current page", async () => {
  vi.spyOn(StorageService, "setItem").mockImplementation(() => {
    throw new Error("Unavailable");
  });
  setMessage("Notice");
  renderMessage();
  await userEvent.click(
    screen.getByRole("link", { name: "Dismiss global message" }),
  );
  expect(screen.queryByText("Notice")).not.toBeInTheDocument();
});
