// The generated schema types must match the committed backend schema (dashboard/api/openapi.json).
// Stale? run `npm run gen:types` (after `uv run python -m dashboard.api.export_openapi` on the API side).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import openapiTS, { astToString, COMMENT_HEADER } from "openapi-typescript";
import { describe, expect, it } from "vitest";

const here = (p: string) => fileURLToPath(new URL(p, import.meta.url));

describe("openapi.d.ts", () => {
  it("is generated from the current dashboard/api/openapi.json", async () => {
    const schema = JSON.parse(readFileSync(here("../../../api/openapi.json"), "utf8"));
    const fresh = COMMENT_HEADER + astToString(await openapiTS(schema));
    const committed = readFileSync(here("./openapi.d.ts"), "utf8");
    expect(committed === fresh, "src/api/openapi.d.ts is stale: run `npm run gen:types`").toBe(true);
  }, 20000);
});
