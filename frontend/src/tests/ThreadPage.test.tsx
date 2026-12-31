import { act } from "@testing-library/react";
import { screen } from "@testing-library/react";
import { waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { ThreadPage } from "src/components/pages/ThreadPage";
import { ThreadReplyPage } from "src/components/pages/ThreadReplyPage";
import { MessageService } from "src/services/MessageService";
import type { Message, ThreadDetails } from "src/services/MessageService";
import type { UserDetails } from "src/services/UserService";
import { UserService } from "src/services/UserService";
import { useSettings } from "src/stores/settings";
import { renderRoute } from "src/tests/renderRoute";
import { beforeEach } from "vitest";
import { describe } from "vitest";
import { expect } from "vitest";
import { test } from "vitest";
import { vi } from "vitest";

const alice = { id: 2, username: "alice", picture: null };
const tester = { id: 1, username: "tester", picture: null };

const makeMessage = (id: number, text: string) =>
  ({
    id,
    sender: id % 2 ? alice : tester,
    receiver: id % 2 ? tester : alice,
    text,
    created: "2026-10-12T10:00:00Z",
    is_read: true,
  }) as unknown as Message;

const makeThread = (overrides: Record<string, unknown> = {}) =>
  ({
    id: 1,
    other_user: alice,
    messages: [
      makeMessage(1, "Which engine?"),
      makeMessage(2, "TR4."),
      makeMessage(3, "Send the savegame?"),
      makeMessage(4, "Here it is."),
    ],
    can_reply: true,
    can_mark_unread: true,
    replies_as_administrator: false,
    ...overrides,
  }) as unknown as ThreadDetails;

const mockThread = (
  overrides: Record<string, unknown> = {},
  paging: Record<string, unknown> = {},
) => {
  const { messages, ...thread } = makeThread(overrides) as ThreadDetails & {
    messages: unknown[];
  };
  vi.spyOn(MessageService, "getThread").mockResolvedValue(thread);
  return vi.spyOn(MessageService, "getThreadMessages").mockImplementation(
    async (searchQuery) =>
      ({
        results:
          searchQuery.sort === "created" ? messages : [...messages].reverse(),
        current_page: 1,
        last_page: 1,
        total_count: messages.length,
        items_on_page: 20,
        disable_paging: false,
        searchQuery,
        ...paging,
      }) as unknown as Awaited<
        ReturnType<typeof MessageService.getThreadMessages>
      >,
  );
};

const renderThread = (entry = "/messages/threads/1") =>
  renderRoute(
    <Routes>
      <Route index element={<ThreadPage />} />
      <Route path="reply" element={<ThreadReplyPage />} />
    </Routes>,
    {
      path: "/messages/threads/:threadId/*",
      entry,
      user: { id: 1, username: "tester", permissions: [] },
    },
  );

describe("ThreadPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(UserService, "getCurrentUser").mockResolvedValue({
      id: 1,
      username: "tester",
      permissions: [],
    } as unknown as UserDetails);
    vi.spyOn(MessageService, "getSettings").mockResolvedValue({
      allow_messages: true,
      blocked_users: [],
    });
  });

  test("shows newest messages first with reply and sort controls above them", async () => {
    mockThread();

    renderThread();

    expect(await screen.findByText(/Conversation with/)).toHaveTextContent(
      "Conversation with alice",
    );
    expect(screen.getByRole("link", { name: "Reply" })).toHaveAttribute(
      "href",
      "/messages/threads/1/reply",
    );
    expect(screen.queryByLabelText(/^Message/)).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sort:" })).toHaveValue(
      "-created",
    );
    const texts = (await screen.findAllByRole("article")).map(
      (article) => article.textContent,
    );
    expect(texts).toEqual([
      expect.stringContaining("Here it is."),
      expect.stringContaining("Send the savegame?"),
      expect.stringContaining("TR4."),
      expect.stringContaining("Which engine?"),
    ]);
    expect(
      screen.getAllByRole("link", { name: "Mark as unread" }),
    ).toHaveLength(1);
  });

  test("pages back through a long conversation", async () => {
    const getMessages = mockThread({}, { current_page: 1, last_page: 2 });

    renderThread();

    expect(await screen.findByText("Here it is.")).toBeInTheDocument();
    expect(getMessages).toHaveBeenLastCalledWith(
      expect.objectContaining({ threadId: 1, page: 1, sort: "-created" }),
    );

    await userEvent.click(screen.getByRole("link", { name: "Next page" }));

    await waitFor(() =>
      expect(getMessages).toHaveBeenLastCalledWith(
        expect.objectContaining({ threadId: 1, page: 2, sort: "-created" }),
      ),
    );
  });

  test("sends a reply", async () => {
    mockThread();
    const reply = vi
      .spyOn(MessageService, "reply")
      .mockResolvedValue(
        makeMessage(5, "On it.") as unknown as Awaited<
          ReturnType<typeof MessageService.reply>
        >,
      );

    renderThread();

    await userEvent.click(await screen.findByRole("link", { name: "Reply" }));
    await userEvent.type(await screen.findByLabelText(/^Message/), "On it.");
    await userEvent.click(screen.getByRole("button", { name: "Send reply" }));

    expect(reply).toHaveBeenCalledWith(1, "On it.");
  });

  test("explains when replying is no longer possible", async () => {
    mockThread({ can_reply: false });

    renderThread();

    expect(
      await screen.findByText("You can no longer reply to this conversation."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Reply" }),
    ).not.toBeInTheDocument();
    expect(
      screen
        .getByText("You can no longer reply to this conversation.")
        .compareDocumentPosition((await screen.findAllByRole("article"))[0]) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  test("marks the conversation unread", async () => {
    mockThread({ can_mark_unread: true });
    const markUnread = vi
      .spyOn(MessageService, "markUnread")
      .mockResolvedValue(undefined);

    renderThread();

    await userEvent.click(
      await screen.findByRole("link", { name: "Mark as unread" }),
    );

    expect(markUnread).toHaveBeenCalledWith(1);
  });

  test("does not offer marking unread without received messages", async () => {
    mockThread({ can_mark_unread: false });

    renderThread();

    expect(await screen.findByText("Here it is.")).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Mark as unread" }),
    ).not.toBeInTheDocument();
  });

  test("refreshes the unread indicator once the thread is read", async () => {
    mockThread();
    const getCurrentUser = vi
      .spyOn(UserService, "getCurrentUser")
      .mockResolvedValue({ id: 1 } as UserDetails);

    renderThread();

    await waitFor(() => expect(getCurrentUser).toHaveBeenCalled());
  });

  test("changing sort resets numbered pagination", async () => {
    const getMessages = mockThread({}, { current_page: 1, last_page: 2 });
    renderThread("/messages/threads/1?page=2");
    await screen.findByText("Here it is.");
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Sort:" }),
      "created",
    );
    await waitFor(() =>
      expect(getMessages).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, sort: "created" }),
      ),
    );
    const articles = await screen.findAllByRole("article");
    expect(articles[0]).toHaveTextContent("Which engine?");
  });

  test("loads older messages through infinite scroll", async () => {
    const callbacks: IntersectionObserverCallback[] = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: IntersectionObserverCallback) {
          callbacks.push(callback);
        }
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    useSettings.setState({ infiniteScroll: true });
    mockThread();
    const getMessages = vi
      .spyOn(MessageService, "getThreadMessages")
      .mockImplementation(async (searchQuery) => ({
        results: [
          makeMessage(
            searchQuery.page === 1 ? 2 : 1,
            searchQuery.page === 1 ? "Newest message" : "Older message",
          ),
        ],
        current_page: Number(searchQuery.page),
        last_page: 2,
        total_count: 2,
        items_on_page: 1,
        next: null,
        previous: null,
        disable_paging: false,
        searchQuery,
      }));
    renderThread();
    expect(await screen.findByText("Newest message")).toBeInTheDocument();
    act(() =>
      callbacks.forEach((callback) =>
        callback(
          [{ isIntersecting: true } as IntersectionObserverEntry],
          {} as IntersectionObserver,
        ),
      ),
    );
    expect(await screen.findByText("Older message")).toBeInTheDocument();
    expect(getMessages).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2, sort: "-created" }),
    );
    expect(screen.getAllByRole("article")).toHaveLength(2);
    act(() =>
      callbacks.forEach((callback) =>
        callback(
          [{ isIntersecting: true } as IntersectionObserverEntry],
          {} as IntersectionObserver,
        ),
      ),
    );
    expect(getMessages).toHaveBeenCalledTimes(2);
  });

  test("administration replies stay on the existing thread", async () => {
    mockThread({ replies_as_administrator: true });
    const reply = vi
      .spyOn(MessageService, "reply")
      .mockResolvedValue(makeMessage(5, "Admin reply"));
    const send = vi.spyOn(MessageService, "send");
    renderThread("/messages/threads/1/reply");
    expect(
      await screen.findByRole("heading", { name: /as Administration/ }),
    ).toBeInTheDocument();
    await userEvent.type(
      await screen.findByLabelText(/^Message/),
      "Admin reply",
    );
    await userEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(reply).toHaveBeenCalledWith(1, "Admin reply"));
    expect(send).not.toHaveBeenCalled();
  });

  test("the reply page respects blocked conversations", async () => {
    mockThread({ can_reply: false });
    renderThread("/messages/threads/1/reply");
    expect(
      await screen.findByText("You can no longer reply to this conversation."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Send reply" }),
    ).not.toBeInTheDocument();
  });
});
