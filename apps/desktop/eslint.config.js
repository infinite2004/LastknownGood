// ESLint 9 flat config for the LastKnownGood desktop frontend.
//
// Type-aware linting is deliberate: the engineering rules require strict
// TypeScript, and rules like no-floating-promises / no-misused-promises are the
// ones that catch real defects in an app driven by async API calls and
// WebSocket streams.
import js from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";

export default tseslint.config(
  {
    ignores: ["dist/**", "node_modules/**", "src-tauri/**", "coverage/**"],
  },
  js.configs.recommended,
  {
    files: ["public/**/*.js"],
    languageOptions: { globals: { ...globals.browser, ...globals.es2022 } },
  },
  // Type-aware rules are scoped to TypeScript sources only: this config file
  // and any plain JS are not in the tsconfig project.
  ...tseslint.configs.recommendedTypeChecked.map((config) => ({
    ...config,
    files: ["**/*.{ts,tsx}"],
  })),
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser, ...globals.es2022 },
      parserOptions: {
        project: ["./tsconfig.json"],
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],

      // The backend is authoritative for safety and workflow; the frontend must
      // never silently swallow a rejected request.
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",

      // Strict typing is a stated engineering rule.
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unnecessary-condition": "off", // noisy against generated API types
      // `disallowTypeAnnotations: false` keeps `typeof import("...")` usable —
      // it is the canonical way to type vitest's `importOriginal`.
      "@typescript-eslint/consistent-type-imports": [
        "error",
        { prefer: "type-imports", disallowTypeAnnotations: false },
      ],
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],

      "no-console": ["warn", { allow: ["warn", "error"] }],
      eqeqeq: ["error", "always", { null: "ignore" }],
    },
  },
  {
    // Test files may lean on testing-library's looser typing.
    files: ["**/*.test.{ts,tsx}", "src/test/**/*.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-unsafe-assignment": "off",
      "@typescript-eslint/no-unsafe-member-access": "off",
      "@typescript-eslint/no-unsafe-argument": "off",
      "@typescript-eslint/no-unsafe-call": "off",
      "@typescript-eslint/no-explicit-any": "off",
    },
  },
  {
    // Build/test config files run in Node and sit outside the app's tsconfig
    // project, so type-aware rules cannot apply to them.
    ...tseslint.configs.disableTypeChecked,
    files: ["*.config.{js,ts,mjs,cjs}"],
    languageOptions: {
      globals: { ...globals.node },
      // Clear the project set by the type-checked block above; these files are
      // intentionally outside tsconfig.json's `include`.
      parserOptions: { project: null, projectService: false },
    },
  },
);
