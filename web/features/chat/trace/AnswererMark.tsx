"use client";

import { Bot } from "lucide-react";
import { agentGlyph } from "@/components/agents/agent-icons";
import type { Answerer } from "./answerer";

/**
 * Who is answering, where DeepGlottt's orb would be: a connected agent's brand
 * mark on a soft tile. While the turn is running a ring breathes around the
 * mark: the same "still working" the orb's motion says, in the agent's shape.
 */
export function AnswererMark({
  answerer,
  working = false,
  size = 18,
}: {
  answerer: Answerer;
  working?: boolean;
  size?: number;
}) {
  // Held in an object, as elsewhere: the glyph is a module constant, not a component made here.
  const glyph = { Icon: agentGlyph(answerer.agent) ?? Bot };
  return (
    <span
      aria-hidden
      data-kind={answerer.kind}
      className={`dt-answerer-mark${working ? " is-working" : ""}`}
      style={{ width: size, height: size }}
    >
      <span className="dt-answerer-tile">
        <glyph.Icon size={Math.round(size * 0.66)} />
      </span>
    </span>
  );
}
