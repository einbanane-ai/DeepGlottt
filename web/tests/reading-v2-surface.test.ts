import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import test from "node:test";

const WORKSPACE_DIR = "components/reading/workspace";
const LIBRARY_DIR = "components/reading/library";

function source(file: string): string {
  return readFileSync(path.resolve(process.cwd(), file), "utf8");
}

/**
 * The workspace is a folder of collaborating modules, not one file. Product
 * invariants ("no browser prompts", "theme tokens only") hold over the whole
 * surface, so assert against the concatenation rather than letting a rule
 * quietly lapse the moment a component moves to a sibling file.
 */
function workspaceSurface(): string {
  return concat(WORKSPACE_DIR);
}

/** The two library views plus the dialog they share. */
function librarySurface(): string {
  return concat(LIBRARY_DIR);
}

function concat(dir: string): string {
  return readdirSync(path.resolve(process.cwd(), dir))
    .filter((name) => /\.tsx?$/.test(name))
    .map((name) => source(path.join(dir, name)))
    .join("\n");
}

test("reading is reachable only through its own workspace", () => {
  const chat = [
    source("app/(workspace)/chat/page.tsx"),
    source("app/(workspace)/chat/[sessionId]/page.tsx"),
  ].join("\n");
  const css = source("app/globals.css");

  // The composer must not offer reading as a chat capability, and the chat
  // shell must not carry the retired split-pane layout.
  assert.doesNotMatch(chat, /immersive_reading|ReaderPane/);
  assert.doesNotMatch(chat, /data-reader-open/);
  assert.doesNotMatch(css, /dt-reader-shell|--reader-width/);
});
