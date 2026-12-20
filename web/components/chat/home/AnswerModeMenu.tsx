"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ArrowUpRight, Bot, MessageCircle, Minus, Plus, UserRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { agentGlyph, agentKindLabel } from "@/components/agents/agent-icons";
import { listPersonas, type PersonaInfo } from "@/lib/personas-api";
import type { ResourceKind } from "@/lib/resource-reuse";
import {
  TrayFoot,
  TrayList,
  TrayMenu,
  TrayOption,
  TrayReuse,
  TraySearch,
  TraySection,
  type TrayPlacement,
} from "./ComposerTrayMenu";
import { PlainVoiceIcon } from "./ComposerIcons";

const BUDGET_MIN = 1;
const BUDGET_MAX = 12;
const SEARCH_FROM = 9;

type Agent = { name: string; kind?: string };

interface Choice<T> {
  options: T[];
  selected: string | null;
  onSelect: (id: string | null) => void;
  loading?: boolean;
  error?: boolean;
}

/** Who a turn can be handed to: `subagent:<name>`, or null for DeepGlottt. */
export interface Answerers {
  value: string | null;
  onChange: (value: string | null) => void;
  agents: Agent[];
}

export interface AnswerModeProps {
  /** DeepGlottt's own register for this conversation; "" is its usual voice. */
  persona?: { value: string; onChange: (persona: string) => void };
  answerers?: Answerers;
  /** Controlled open state, so `/persona` can open this list. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export interface AgentLinkProps {
  agents: Choice<Agent> & {
    /** Most times DeepGlottt may ask the agent in one turn. */
    budget?: number | null;
    onBudgetChange?: (budget: number) => void;
  };
}

function AgentFace({ kind, size }: { kind?: string; size: number }) {
  // Held in an object, as elsewhere: the glyph is a module constant, not a component made here.
  const glyph = { Icon: agentGlyph(kind) ?? Bot };
  return <glyph.Icon size={size} className="shrink-0" />;
}

/**
 * How this conversation is answered — the right end of the composer tray.
 *
 * Two questions in one list: in what voice DeepGlottt answers, and who answers
 * at all. Choosing a connected agent hands the turn to it whole: it gets the
 * message as written, its reply is the answer, and its work shows in the
 * conversation the way DeepGlottt's own does. Asking an agent something on
 * DeepGlottt's behalf is a different thing and lives in the agent menu beside
 * this one.
 */
export default function AnswerModeMenu({
  persona,
  answerers,
  open,
  onOpenChange,
  placement,
}: AnswerModeProps & { placement: TrayPlacement }) {
  const { t } = useTranslation();
  const chosen = answerers?.value ?? "";
  const kind = chosen.slice(0, Math.max(0, chosen.indexOf(":")));
  const id = kind ? chosen.slice(kind.length + 1) : "";
  const agent = kind === "subagent" ? answerers?.agents.find((item) => item.name === id) : undefined;
  // The trigger names whoever answers; a voice only when DeepGlottt does.
  let icon: ReactNode = <UserRound size={14} strokeWidth={1.7} className="shrink-0" />;
  let value = persona?.value || t("Default");
  if (kind === "subagent") {
    icon = <AgentFace kind={agent?.kind} size={14} />;
    value = id;
  }
  return (
    <TrayMenu
      icon={icon}
      label={t("Preferences")}
      value={value}
      active={Boolean(chosen || persona?.value)}
      placement={placement}
      align="end"
      open={onOpenChange ? open : undefined}
      onOpenChange={onOpenChange}
    >
      {(close) => <AnswerList persona={persona} answerers={answerers} close={close} />}
    </TrayMenu>
  );
}

function AnswerList({
  persona,
  answerers,
  close,
}: Pick<AnswerModeProps, "persona" | "answerers"> & { close: () => void }) {
  const { t } = useTranslation();
  const [personas, setPersonas] = useState<PersonaInfo[]>([]);
  const [query, setQuery] = useState("");
  const wantsPersonas = Boolean(persona);
  useEffect(() => {
    if (!wantsPersonas) return;
    let alive = true;
    void listPersonas()
      .then((items) => {
        if (alive) setPersonas(items);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [wantsPersonas]);

  const needle = query.trim().toLocaleLowerCase();
  const matches = (...text: (string | undefined)[]) =>
    !needle || text.join(" ").toLocaleLowerCase().includes(needle);
  const styleRows = personas.filter((item) => matches(item.name, item.description));
  const agentRows = answerers?.agents.filter((item) => matches(item.name)) ?? [];
  const total = personas.length + (answerers?.agents.length ?? 0);
  const pick = (value: string | null) => {
    answerers?.onChange(value);
    close();
  };
  const reuse: ResourceKind[] = persona ? ["persona"] : [];

  return (
    <>
      {total >= SEARCH_FROM && (
        <TraySearch value={query} onChange={setQuery} placeholder={t("composer.tray.searchAnswer")} />
      )}
      <TrayList label={t("Preferences")}>
        {persona && (
          <TraySection title={t("Response style")}>
            {matches(t("Default")) && (
              <TrayOption
                selected={!persona.value}
                onSelect={() => {
                  persona.onChange("");
                  close();
                }}
                leading={<PlainVoiceIcon size={16} strokeWidth={1.6} />}
                title={t("Default")}
                meta={t("No persona — the assistant's standard behavior")}
              />
            )}
            {styleRows.map((item) => (
              <TrayOption
                key={item.name}
                selected={persona.value === item.name}
                onSelect={() => {
                  persona.onChange(item.name);
                  close();
                }}
                leading={<UserRound size={14} strokeWidth={1.7} />}
                title={item.name}
                meta={item.description}
              />
            ))}
          </TraySection>
        )}
        {answerers && (
          <TraySection title={t("composer.tray.whoAnswers")} hint={t("composer.tray.whoAnswersHint")}>
            {matches("DeepGlottt") && (
              <TrayOption
                selected={!answerers.value}
                onSelect={() => pick(null)}
                leading={<MessageCircle size={14} strokeWidth={1.7} />}
                title={t("composer.tray.deepglottt")}
                meta={t("composer.tray.deepglotttAnswers")}
              />
            )}
            {agentRows.map((item) => (
              <TrayOption
                key={`subagent:${item.name}`}
                selected={answerers.value === `subagent:${item.name}`}
                onSelect={() => pick(`subagent:${item.name}`)}
                leading={<AgentFace kind={item.kind} size={15} />}
                title={item.name}
                meta={agentKindLabel(item.kind) || undefined}
              />
            ))}
            {!needle && !agentRows.length && (
              <p className="dt-tray-empty">{t("composer.tray.noHandOff")}</p>
            )}
          </TraySection>
        )}
        {needle && !styleRows.length && !agentRows.length && (
          <p className="dt-tray-empty">{t("navigation.noResults")}</p>
        )}
      </TrayList>
      <TrayFoot>
        {reuse.length > 0 && <TrayReuse kinds={reuse} />}
        <Link href="/personalization" prefetch={false} onClick={close}>
          {t("navigation.personalization")}
          <ArrowUpRight size={13} strokeWidth={1.9} />
        </Link>
      </TrayFoot>
    </>
  );
}

/**
 * DeepGlottt working with a connected agent — the tray's agent menu.
 *
 * Here DeepGlottt still answers: it puts questions to the agent and writes the
 * reply from what it said. None while the turn is handed to someone outright.
 */
export function AgentLinkMenu({ agents, placement }: AgentLinkProps & { placement: TrayPlacement }) {
  const { t } = useTranslation();
  const agent = agents.options.find((item) => item.name === agents.selected);
  return (
    <TrayMenu
      icon={agents.selected ? <AgentFace kind={agent?.kind} size={14} /> : <Bot size={14} strokeWidth={1.7} className="shrink-0" />}
      label={t("Agents")}
      value={agents.selected ?? ""}
      active={Boolean(agents.selected)}
      placement={placement}
      align="end"
    >
      {(close) => (
        <>
          <TrayList label={t("Agents")}>
            <TraySection title={t("Ask subagent")} hint={t("composer.tray.askAgentHint")}>
              {agents.options.map((item) => {
                const chosen = agents.selected === item.name;
                return (
                  <div key={item.name}>
                    <TrayOption
                      selected={chosen}
                      onSelect={() => {
                        agents.onSelect(chosen ? null : item.name);
                        // Stay open on a new pick so its round limit can be set.
                        if (chosen || !agents.onBudgetChange) close();
                      }}
                      leading={<AgentFace kind={item.kind} size={15} />}
                      title={item.name}
                      meta={agentKindLabel(item.kind) || undefined}
                    />
                    {chosen && agents.onBudgetChange && (
                      <Budget value={agents.budget ?? null} onChange={agents.onBudgetChange} />
                    )}
                  </div>
                );
              })}
            </TraySection>
          </TrayList>
          <TrayFoot>
            <TrayReuse kinds={["agent"]} />
          </TrayFoot>
        </>
      )}
    </TrayMenu>
  );
}

/** How many times DeepGlottt may ask the chosen agent this turn. */
function Budget({ value, onChange }: { value: number | null; onChange: (value: number) => void }) {
  const { t } = useTranslation();
  const current = value ?? BUDGET_MIN;
  return (
    <div className="dt-tray-budget">
      <span>{t("Max rounds DeepGlottt may ask")}</span>
      <span className="flex items-center gap-1">
        <button
          type="button"
          aria-label={t("Fewer rounds")}
          disabled={current <= BUDGET_MIN}
          onClick={() => onChange(Math.max(BUDGET_MIN, current - 1))}
        >
          <Minus size={12} />
        </button>
        <span className="dt-tray-budget-value">{value ?? "–"}</span>
        <button
          type="button"
          aria-label={t("More rounds")}
          disabled={current >= BUDGET_MAX}
          onClick={() => onChange(Math.min(BUDGET_MAX, current + 1))}
        >
          <Plus size={12} />
        </button>
      </span>
    </div>
  );
}
