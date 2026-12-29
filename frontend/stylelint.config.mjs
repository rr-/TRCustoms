import themeColors from "./lint/theme-colors.mjs";

export default {
  ignoreFiles: ["src/themes.css"],
  plugins: [themeColors],
  rules: { "trcustoms/no-literal-colors": true },
};
