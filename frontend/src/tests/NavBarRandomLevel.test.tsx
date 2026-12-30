import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { NavBar } from "src/components/common/NavBar";
import { LevelService } from "src/services/LevelService";
import { expect, test, vi } from "vitest";

const History = () => {
  const location = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output aria-label="Current path">{location.pathname}</output>
      <button onClick={() => navigate(-1)}>History back</button>
      <button onClick={() => navigate(1)}>History forward</button>
    </>
  );
};

const renderNav = () =>
  render(
    <MemoryRouter>
      <NavBar />
      <History />
    </MemoryRouter>,
  );

test("dice chooses concrete URLs that remain stable through back and forward", async () => {
  const choose = vi
    .spyOn(LevelService, "getRandomLevel")
    .mockResolvedValueOnce({ id: 11, name: "First", cover: null } as never)
    .mockResolvedValueOnce({ id: 22, name: "Second", cover: null } as never);
  renderNav();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Random level" }));
  expect(screen.getByLabelText("Current path")).toHaveTextContent("/levels/11");
  await user.click(screen.getByRole("button", { name: "Random level" }));
  expect(screen.getByLabelText("Current path")).toHaveTextContent("/levels/22");
  await user.click(screen.getByRole("button", { name: "History back" }));
  expect(screen.getByLabelText("Current path")).toHaveTextContent("/levels/11");
  await user.click(screen.getByRole("button", { name: "History forward" }));
  expect(screen.getByLabelText("Current path")).toHaveTextContent("/levels/22");
  expect(choose).toHaveBeenCalledTimes(2);
});

test("a failed choice can be retried without navigating", async () => {
  vi.spyOn(LevelService, "getRandomLevel")
    .mockRejectedValueOnce(new Error("Offline"))
    .mockResolvedValueOnce({ id: 11, name: "First", cover: null } as never);
  renderNav();
  await userEvent.click(screen.getByRole("button", { name: "Random level" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Please try again",
  );
  expect(screen.getByLabelText("Current path")).toHaveTextContent(/^\/$/);
  await userEvent.click(screen.getByRole("button", { name: "Random level" }));
  expect(screen.getByLabelText("Current path")).toHaveTextContent("/levels/11");
});

test("a slow choice does not override subsequent navigation", async () => {
  let finish!: (value: never) => void;
  vi.spyOn(LevelService, "getRandomLevel").mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  renderNav();
  await userEvent.click(screen.getByRole("button", { name: "Random level" }));
  expect(screen.getByRole("button", { name: "Random level" })).toBeDisabled();
  await userEvent.click(screen.getByRole("link", { name: "Levels" }));
  await act(async () => {
    finish({ id: 11, name: "First", cover: null } as never);
  });
  expect(screen.getByLabelText("Current path")).toHaveTextContent(/^\/levels$/);
});
