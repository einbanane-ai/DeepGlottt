"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Toggle } from "@/components/settings/Toggle";
import { SettingRow, SettingSection, SettingsPageHeader } from "@/components/settings/shared";
import {
  getOverview,
  LANGUAGE_ACCENT,
  updatePet,
  type LanguageSummary,
} from "@/features/languages/api";
import { AiTutorPanel } from "@/features/languages/components/AiTutor";

/** Everything about learning in one place: the pet, and a door into each language's settings. */
export default function LanguagesSettingsSection() {
  const { t } = useTranslation();
  const [languages, setLanguages] = useState<LanguageSummary[]>([]);
  const [petName, setPetName] = useState("");
  const [savedName, setSavedName] = useState("");
  const [desktop, setDesktop] = useState(false);
  const [desktopOffered, setDesktopOffered] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getOverview()
      .then(overview => {
        setLanguages(overview.languages);
        setPetName(overview.learner.pet_name);
        setSavedName(overview.learner.pet_name);
        setDesktop(Boolean(overview.learner.desktop_pet));
        setDesktopOffered(overview.learner.desktop_pet_offered !== false);
      })
      .catch(() => setError(t("Couldn't load your languages.")));
  }, [t]);

  const save = (body: { name?: string; desktop?: boolean }) => {
    setError("");
    updatePet(body)
      .then(pet => {
        setSavedName(pet.pet_name);
        setPetName(pet.pet_name);
        setDesktop(Boolean(pet.desktop_pet));
      })
      .catch(() => setError(t("Couldn't save. Try again.")));
  };

  const name = savedName || "Glotti";
  const field =
    "w-44 rounded-lg border border-[var(--border)] bg-[var(--background)] px-2.5 py-1.5 text-[13px] outline-none focus:border-[var(--primary)]";
  const linkButton =
    "rounded-lg border border-[var(--border)] px-3 py-1.5 text-[13px] hover:bg-[var(--muted)]";

  return (
    <div className="space-y-8">
      <SettingsPageHeader title={t("settings.nav.languages")} description={t("Your pet and the languages you study.")} />
      {error && <p className="text-[13px] text-[var(--destructive)]">{error}</p>}

      <SettingSection title={name}>
        <SettingRow
          title={t("Name")}
          control={
            <form
              className="flex gap-2"
              onSubmit={event => {
                event.preventDefault();
                save({ name: petName });
              }}
            >
              <input value={petName} maxLength={24} onChange={event => setPetName(event.target.value)} className={field} aria-label={t("Name")} />
              <button type="submit" className={linkButton} disabled={!petName.trim() || petName.trim() === savedName}>
                {t("Save")}
              </button>
            </form>
          }
        />
        {desktopOffered && (
          <SettingRow
            title={t("settings.desktopPet", { name })}
            description={t("settings.desktopPetHelp", { name })}
            control={
              <Toggle
                checked={desktop}
                onChange={next => {
                  setDesktop(next);
                  save({ desktop: next });
                }}
              />
            }
          />
        )}
      </SettingSection>

      <SettingSection title={t("AI tutor")} description={t("tutor.intro")}>
        <div className="py-3">
          <AiTutorPanel />
        </div>
      </SettingSection>

      <SettingSection title={t("Languages")}>
        {languages.map(language => (
          <SettingRow
            key={language.code}
            title={`${language.native_name} · ${t(language.name)}`}
            description={
              language.profile.active
                ? `${language.profile.level} · ${t(language.profile.mode === "reactivation" ? "Refresher" : "Beginner")}`
                : t("Paused")
            }
            control={
              <Link href={`/languages/${language.code}?tab=settings`} className={`${linkButton} inline-flex items-center gap-2`}>
                <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: LANGUAGE_ACCENT[language.code] }} />
                {t("Settings")}
              </Link>
            }
          />
        ))}
        <SettingRow
          title={t("Edit languages")}
          description={t("settings.editLanguagesHelp")}
          control={
            <Link href="/languages/welcome" className={linkButton}>
              {t("Edit languages")}
            </Link>
          }
        />
      </SettingSection>
    </div>
  );
}
