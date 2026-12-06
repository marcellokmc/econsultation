import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
      // Resetting form/dialog state when it opens and syncing from browser storage after mount are
      // deliberate effect patterns here.
      "react-hooks/set-state-in-effect": "off",
      // react-hook-form's watch() is not compiler-memoizable; components still work (not compiled).
      "react-hooks/incompatible-library": "off",
      // Full reloads on logout/session expiry are intentional: they drop every in-memory cache.
      "@next/next/no-location-assign-relative-destination": "off",
    },
  },
  {
    ignores: [".next/**", "node_modules/**", "public/sw.js", "next-env.d.ts", "lib/generated/**", "playwright-report/**", "test-results/**"],
  },
];

export default config;
