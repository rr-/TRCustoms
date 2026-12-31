import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LevelLabels } from "src/components/common/LevelLabels";
import { expect, test } from "vitest";

test("hides the labels row when no labels apply", () => {
  render(<LevelLabels level={{ labels: [] }} />);
  expect(
    screen.queryByRole("list", { name: "Level labels" }),
  ).not.toBeInTheDocument();
});

test("renders all five labels as named buttons for keyboard and Vimium", () => {
  render(
    <LevelLabels
      level={{
        labels: ["debut", "event", "holiday", "creative-ai-use", "best-work"],
      }}
    />,
  );
  expect(
    screen
      .getAllByRole("button")
      .map((button) => button.getAttribute("aria-label")),
  ).toEqual(["Debut", "Event", "Holiday", "Creative AI Use", "Best Work"]);
  expect(
    screen.getByRole("button", { name: "Debut" }),
  ).toHaveAccessibleDescription(
    /The first publicly released custom level for one or more of its authors\./,
  );
  expect(
    screen.getByRole("button", { name: "Best Work" }),
  ).toHaveAccessibleDescription(
    /The author's most positively rated solo custom level\./,
  );
  expect(
    screen.getByRole("button", { name: "Holiday" }),
  ).toHaveAccessibleDescription(/Themed around a holiday/);
});

test("supports keyboard focus and Escape dismissal", async () => {
  render(<LevelLabels level={{ labels: ["holiday"] }} />);
  const button = screen.getByRole("button", { name: "Holiday" });
  await userEvent.tab();
  expect(button).toHaveFocus();
  await userEvent.keyboard("{Escape}");
  expect(button).not.toHaveFocus();
  await userEvent.click(button);
  expect(button).toHaveFocus();
});
