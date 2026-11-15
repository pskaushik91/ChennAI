// @vitest-environment node
// T6.4: the committed contract types are exactly what the committed schema compiles to. `make gen`
// keeps the schema in step with platform/contracts (the contract suite checks that half).
import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";
import { OUTPUT_PATH, compileContractTypes } from "../scripts/contract-types.mjs";

test("src/contract.generated.ts matches contract/chat.schema.json — run `npm run gen:types`", async () => {
  expect(await readFile(OUTPUT_PATH, "utf8")).toBe(await compileContractTypes());
});
