import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["tests/client/**/*.test.ts"],
    environment: "jsdom",
    coverage: {
      provider: "v8",
      include: ["frontend/**/*.ts"],
      reporter: ["text", "html"],
      thresholds: { lines: 90, statements: 90, functions: 90, branches: 90 },
    },
  },
});
