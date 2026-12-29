import colorNames from "color-name";
import parseValue from "postcss-value-parser";
import stylelint from "stylelint";

const ruleName = "trcustoms/no-literal-colors";
const namedColors = new Set(Object.keys(colorNames));
const colorFunctions = new Set([
  "rgb",
  "rgba",
  "hsl",
  "hsla",
  "hwb",
  "lab",
  "lch",
  "oklab",
  "oklch",
  "color",
  "device-cmyk",
  "light-dark",
]);
const messages = stylelint.utils.ruleMessages(ruleName, {
  rejected: (value) =>
    `Use a theme variable instead of literal color "${value}". Define colors in src/themes.css.`,
});

const rule = (enabled) => (root, result) => {
  if (!enabled) return;
  root.walkDecls((declaration) => {
    parseValue(declaration.value).walk((node) => {
      const value = node.value.toLowerCase();
      // URLs and quoted strings may contain color-like text, but aren't colors.
      if (node.type === "function" && value === "url") return false;
      let literal =
        node.type === "word" &&
        (/^#[\da-f]{3,8}$/i.test(value) || namedColors.has(value));
      if (node.type === "function" && colorFunctions.has(value)) {
        const parts = node.nodes.filter(
          (part) => part.type !== "space" && part.type !== "comment",
        );
        // Relative adjustments of theme colors are allowed, as are functions
        // which select between theme colors (light-dark).
        const relative =
          parts[0]?.value === "from" &&
          parts[1]?.type === "function" &&
          parts[1]?.value === "var";
        literal = value !== "light-dark" && !relative;
      }
      if (literal) {
        stylelint.utils.report({
          ruleName,
          result,
          node: declaration,
          message: messages.rejected(parseValue.stringify(node)),
          word: parseValue.stringify(node),
        });
        return false;
      }
    });
  });
};

rule.ruleName = ruleName;
rule.messages = messages;
export default stylelint.createPlugin(ruleName, rule);
