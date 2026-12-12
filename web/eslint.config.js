import ts from "typescript-eslint";
export default ts.config(
  { ignores: ["src/contract.ts"] },
  ...ts.configs.recommended,
  {
    rules: {
      "@typescript-eslint/consistent-type-assertions": [
        "error",
        { assertionStyle: "never" },
      ],
    },
  },
);
