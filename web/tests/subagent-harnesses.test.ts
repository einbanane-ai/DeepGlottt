import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";

const readWebFile = (...parts: string[]) =>
  readFileSync(path.join(process.cwd(), ...parts), "utf8");

const HARNESSES = [
  { kind: "grok", route: "grok", label: "Grok CLI" },
  { kind: "hermes", route: "hermes", label: "Hermes Agent" },
  { kind: "openclaw", route: "openclaw", label: "OpenClaw" },
  {
    kind: "deepseek_harness",
    route: "deepseek-harness",
    label: "DeepSeek Harness",
  },
] as const;

test("new harnesses are present in connected-agent labels and glyph dispatch", () => {
  const icons = readWebFile("components", "agents", "agent-icons.tsx");
  // The names and the glyphs live side by side, shared by the agents page and
  // the composer's menus.
  const labels = icons.slice(icons.indexOf("export function agentKindLabel"));

  for (const harness of HARNESSES) {
    assert.match(labels, new RegExp(`kind === ["']${harness.kind}["']`));
    assert.match(labels, new RegExp(harness.label));
    assert.match(icons, new RegExp(`kind === ["']${harness.kind}["']`));
  }
});

