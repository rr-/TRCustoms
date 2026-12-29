import config from "../../stylelint.config.mjs";
import path from "node:path";
import stylelint from "stylelint";
import { expect, test } from "vitest";

const lint = async (code: string, file = "component.css") =>
  stylelint.lint({ code, codeFilename: path.resolve(file), config });

test.each([
  "#d9a441",
  "#fff",
  "#0008",
  "white",
  "lemonchiffon",
  "rgb(10 20 30)",
  "rgba(0, 0, 0, 0.5)",
  "hsl(20 30% 40%)",
  "oklch(50% 0.2 30)",
  "color(display-p3 1 0 0)",
  "var(--accent, #fff)",
  "color-mix(in srgb, var(--accent), red 20%)",
])(
  "rejects literal colors including custom-property values: %s",
  async (value) => {
    const result = await lint(`.label { --tooltip-bg: ${value}; }`);
    expect(result.errored).toBe(true);
    expect(result.results[0].warnings[0].rule).toBe(
      "trcustoms/no-literal-colors",
    );
  },
);

test.each([
  "var(--link-color)",
  "currentColor",
  "transparent",
  "inherit",
  "none",
  "color-mix(in srgb, var(--accent), transparent 20%)",
  "lch(from var(--accent) calc(l + 5) c h)",
  "light-dark(var(--light), var(--dark))",
  'url("red.png")',
  '"white"',
])("allows theme-derived colors and non-color values: %s", async (value) => {
  expect((await lint(`.label { color: ${value}; }`)).errored).toBe(false);
});

test("color literals are permitted in the theme file", async () => {
  expect(
    (await lint("[data-theme] { --accent: #d9a441; }", "src/themes.css"))
      .errored,
  ).toBe(false);
});

test("does not mistake selectors and comments for literal colors", async () => {
  expect(
    (await lint("#fff { /* red #000 */ color: var(--fg-color); }")).errored,
  ).toBe(false);
});
