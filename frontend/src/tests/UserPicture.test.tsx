import { render, screen } from "@testing-library/react";
import { UserPicture } from "src/components/common/UserPicture";
import type { UserNested } from "src/services/UserService";
import { defaultConfig, useConfig } from "src/stores/config";
import { expect, test } from "vitest";

const administrator = {
  id: 99,
  username: "Administration",
  picture: null,
} as unknown as UserNested;

test("the Administration avatar uses the same logo as its profile", () => {
  useConfig.setState({ config: { ...defaultConfig, administrator } });
  render(<UserPicture user={administrator} />);
  const avatar = screen.getByRole("img", { name: "Avatar for Administration" });
  expect(avatar.querySelector("svg")).toHaveAttribute(
    "viewBox",
    "0 0 441.8 668.86",
  );
  expect(
    document.querySelector('img[src="/anonymous.svg"]'),
  ).not.toBeInTheDocument();
});

test("normal accounts retain their avatar fallback", () => {
  useConfig.setState({ config: { ...defaultConfig, administrator } });
  render(<UserPicture user={{ ...administrator, id: 2, username: "alice" }} />);
  expect(screen.getByRole("img", { name: "Avatar for alice" })).toHaveAttribute(
    "src",
    "/anonymous.svg",
  );
});
