import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

const EDITOR = path.resolve(
  process.cwd(),
  "components/settings/ServiceConfigEditor.tsx",
);
const CONTEXT = path.resolve(
  process.cwd(),
  "lib/model-catalog-types.ts",
);
const MAIN = path.resolve(
  process.cwd(),
  "components/settings/SettingsMain.tsx",
);
const TOOLBAR = path.resolve(
  process.cwd(),
  "components/settings/SettingsToolbar.tsx",
);
const EN = path.resolve(process.cwd(), "locales/en/app.json");
const ZH = path.resolve(process.cwd(), "locales/zh/app.json");

test("API format settings copy stays in sync across locales", () => {
  const en = JSON.parse(readFileSync(EN, "utf8")) as Record<string, unknown>;
  const zh = JSON.parse(readFileSync(ZH, "utf8")) as Record<string, unknown>;
  const keys = [
    "API format",
    "Auto (recommended)",
    "OpenAI Chat Completions",
    "OpenAI Responses",
    "Anthropic Messages",
    "Chat Completions for most endpoints; Responses for OpenAI reasoning models, with fallback.",
    "Send every request to /v1/chat/completions.",
    "Send every request to /v1/responses. Endpoint errors are returned without falling back.",
    "Send every request as Anthropic Messages (/v1/messages).",
  ];

  for (const key of keys) {
    assert.equal(typeof en[key], "string", `missing English copy: ${key}`);
    assert.equal(typeof zh[key], "string", `missing Chinese copy: ${key}`);
  }
});
