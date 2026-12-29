"use client";

import { useEffect, useState } from "react";
import { BookOpen, Languages, MessageCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { getChatFocus, LANGUAGE_ACCENT, type ChatFocusLanguage } from "@/features/languages/api";
import { TrayList, TrayMenu, TrayOption, TraySearch, TraySection, type TrayPlacement } from "./ComposerTrayMenu";

/** The server reads at most this many lessons into one conversation. */
const MAX_LESSONS = 5;
const SEARCH_FROM = 9;

export interface TrayLanguage {
  /** "pl" or "pl:<lesson id>,<lesson id>"; null when no language is chosen. */
  focus: string | null;
  onFocusChange: (focus: string | null) => void;
  /** The language answers are written in; "" follows the account's default. */
  reply?: {
    value: string;
    onChange: (language: string) => void;
    options: readonly { value: string; label: string }[];
    defaultLabel: string;
    disabled?: boolean;
  };
}

export function parseFocus(focus: string | null): { code: string; lessons: string[] } {
  const [code = "", picked = ""] = (focus ?? "").split(":");
  return { code, lessons: picked.split(",").filter(Boolean) };
}

export function formatFocus(code: string, lessons: string[]): string | null {
  if (!code) return null;
  return lessons.length ? `${code}:${lessons.join(",")}` : code;
}

function Dot({ code }: { code: string }) {
  const color = (LANGUAGE_ACCENT as Record<string, string>)[code] ?? "var(--border)";
  return <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />;
}

/**
 * Everything about language in one list: which one the conversation is about,
 * which of its textbook lessons to bring along, and which language to answer in.
 */
export default function LanguageMenu({ focus, onFocusChange, reply, placement }: TrayLanguage & { placement: TrayPlacement }) {
  const { t } = useTranslation();
  const [languages, setLanguages] = useState<ChatFocusLanguage[]>([]);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  // Read again with each opening: a lesson may have been passed or added since.
  useEffect(() => {
    const controller = new AbortController();
    getChatFocus(controller.signal)
      .then((data) => setLanguages(data.languages))
      .catch(() => undefined);
    return () => controller.abort();
  }, [open]);

  const { code, lessons } = parseFocus(focus);
  const chosen = languages.find((item) => item.code === code);
  const replyLabel = reply?.value ? reply.options.find((item) => item.value === reply.value)?.label ?? reply.value : "";
  // Short enough for the button: "Deutsch +2 → Deutsch" is two lessons, answered in German.
  const value = [
    code && (chosen?.native_name ?? code.toUpperCase()),
    lessons.length > 0 && `+${lessons.length}`,
    replyLabel && `→ ${replyLabel}`,
  ].filter(Boolean).join(" ");
  const needle = query.trim().toLocaleLowerCase();
  const rows = chosen?.lessons.filter((lesson) => lesson.title.toLocaleLowerCase().includes(needle)) ?? [];
  // The learner's own languages; `/language` still offers every other one.
  const replies = reply?.options.filter((item) => item.value === reply.value || languages.some((own) => own.code === item.value)) ?? [];

  // Nothing studied yet and nothing chosen: the button would open an empty list.
  if (!languages.length && !value) return null;

  return (
    <TrayMenu
      icon={<Languages size={14} strokeWidth={1.7} className="shrink-0" />}
      label={t("Language")}
      value={value || undefined}
      active={Boolean(value)}
      placement={placement}
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery("");
      }}
    >
      {() => (
        <>
          <TrayList label={t("Language")} multi>
            <TraySection title={t("composer.language.about")}>
              {languages.map((item) => (
                <TrayOption
                  key={item.code}
                  selected={item.code === code}
                  // The chosen one again is the way back to no language in particular.
                  onSelect={() => {
                    setQuery("");
                    onFocusChange(item.code === code ? null : item.code);
                  }}
                  leading={<Dot code={item.code} />}
                  title={<span lang={item.code}>{item.native_name}</span>}
                  meta={item.level}
                />
              ))}
            </TraySection>
            {chosen && (
              <TraySection title={t("composer.language.lessons")} hint={t("composer.language.lessonsHint", { n: MAX_LESSONS })}>
                {chosen.lessons.length >= SEARCH_FROM && (
                  <TraySearch value={query} onChange={setQuery} placeholder={t("composer.language.searchLessons")} />
                )}
                {rows.map((lesson) => {
                  const picked = lessons.includes(lesson.id);
                  return (
                    <TrayOption
                      key={lesson.id}
                      selected={picked}
                      disabled={!picked && lessons.length >= MAX_LESSONS}
                      onSelect={() =>
                        onFocusChange(formatFocus(code, picked ? lessons.filter((id) => id !== lesson.id) : [...lessons, lesson.id]))
                      }
                      leading={<BookOpen size={14} strokeWidth={1.7} />}
                      title={lesson.title}
                      meta={lesson.current ? t("composer.language.current") : lesson.passed ? t("composer.language.passed") : undefined}
                    />
                  );
                })}
                {!rows.length && (
                  <p className="dt-tray-empty">{t(chosen.lessons.length ? "navigation.noResults" : "composer.language.noLessons")}</p>
                )}
              </TraySection>
            )}
            {reply && (
              <TraySection title={t("composer.language.reply")}>
                {[{ value: "", label: `${t("Account default")} (${reply.defaultLabel})` }, ...replies].map((item) => (
                  <TrayOption
                    key={item.value || "default"}
                    selected={item.value === reply.value}
                    disabled={reply.disabled}
                    onSelect={() => reply.onChange(item.value)}
                    leading={item.value ? <Dot code={item.value} /> : <MessageCircle size={14} strokeWidth={1.7} />}
                    title={<span lang={item.value || undefined}>{item.label}</span>}
                  />
                ))}
              </TraySection>
            )}
          </TrayList>
        </>
      )}
    </TrayMenu>
  );
}
