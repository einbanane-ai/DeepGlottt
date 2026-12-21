//! The app's own words, in the Mac's language.
//!
//! One file per language in ui/locales, shared with the setup screens (they get theirs through
//! the `messages` command). A missing message falls back to English. The language is the first
//! of the Mac's preferred languages that DeepGlottt speaks; DEEPGLOTTT_LANG overrides it.

use std::fmt::Display;
#[cfg(target_os = "macos")]
use std::process::Command;
use std::sync::OnceLock;

use serde_json::{Map, Value};

pub const LANGUAGES: [&str; 13] = ["en", "de", "fr", "hu", "it", "ja", "ko", "pl", "pt", "tr", "uk", "vi", "zh"];

fn source(lang: &str) -> &'static str {
    match lang {
        "de" => include_str!("../../ui/locales/de.json"),
        "fr" => include_str!("../../ui/locales/fr.json"),
        "hu" => include_str!("../../ui/locales/hu.json"),
        "it" => include_str!("../../ui/locales/it.json"),
        "ja" => include_str!("../../ui/locales/ja.json"),
        "ko" => include_str!("../../ui/locales/ko.json"),
        "pl" => include_str!("../../ui/locales/pl.json"),
        "pt" => include_str!("../../ui/locales/pt.json"),
        "tr" => include_str!("../../ui/locales/tr.json"),
        "uk" => include_str!("../../ui/locales/uk.json"),
        "vi" => include_str!("../../ui/locales/vi.json"),
        "zh" => include_str!("../../ui/locales/zh.json"),
        _ => include_str!("../../ui/locales/en.json"),
    }
}

fn parse(lang: &str) -> Map<String, Value> {
    match serde_json::from_str(source(lang)) {
        Ok(Value::Object(map)) => map,
        _ => Map::new(),
    }
}

/// "de-DE", "zh-Hans-CN", "pt_BR" → the language DeepGlottt speaks, if it does.
pub fn normalize(tag: &str) -> Option<&'static str> {
    let tag = tag.trim().trim_matches(|c| c == '"' || c == ',').to_ascii_lowercase().replace('_', "-");
    let base = tag.split('-').next()?;
    LANGUAGES.iter().copied().find(|l| *l == base)
}

/// The first preferred language DeepGlottt speaks, else English.
pub fn detect<S: AsRef<str>>(preferred: &[S]) -> &'static str {
    preferred.iter().find_map(|t| normalize(t.as_ref())).unwrap_or("en")
}

/// Linux: LANGUAGE is a preference list ("de:en"); LC_ALL, LC_MESSAGES and LANG name one.
#[cfg(not(target_os = "macos"))]
fn system_languages() -> Vec<String> {
    if let Ok(lang) = std::env::var("DEEPGLOTTT_LANG") {
        return vec![lang];
    }
    let mut found = Vec::new();
    for var in ["LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"] {
        if let Ok(value) = std::env::var(var) {
            found.extend(value.split(':').map(|v| v.split('.').next().unwrap_or("").to_string()).filter(|v| !v.is_empty() && v != "C" && v != "POSIX"));
        }
    }
    found
}

/// `defaults read -g AppleLanguages` prints a list like ( "de-DE", en ).
#[cfg(target_os = "macos")]
fn system_languages() -> Vec<String> {
    if let Ok(lang) = std::env::var("DEEPGLOTTT_LANG") {
        return vec![lang];
    }
    Command::new("/usr/bin/defaults")
        .args(["read", "-g", "AppleLanguages"])
        .output()
        .map(|o| {
            String::from_utf8_lossy(&o.stdout)
                .lines()
                .map(|l| l.trim().trim_end_matches(',').trim_matches('"').to_string())
                .filter(|l| !l.is_empty() && l != "(" && l != ")")
                .collect()
        })
        .unwrap_or_default()
}

pub fn lang() -> &'static str {
    static LANG: OnceLock<&'static str> = OnceLock::new();
    // Tests check the English wording, whatever this Mac's language.
    LANG.get_or_init(|| if cfg!(test) { "en" } else { detect(&system_languages()) })
}

/// Every message in `lang`, English where a translation is missing. A message can have a
/// Linux wording under "key@linux" ("this computer" where the Mac says "this Mac").
pub fn strings(lang: &str) -> Map<String, Value> {
    strings_for(lang, !cfg!(target_os = "macos"))
}

fn strings_for(lang: &str, linux: bool) -> Map<String, Value> {
    let mut all = parse("en");
    if lang != "en" {
        for (k, v) in parse(lang) {
            if v.as_str().is_some_and(|s| !s.is_empty()) {
                all.insert(k, v);
            }
        }
    }
    let variants: Vec<(String, Value)> = all
        .iter()
        .filter_map(|(k, v)| k.strip_suffix("@linux").map(|base| (base.to_string(), v.clone())))
        .collect();
    all.retain(|k, _| !k.ends_with("@linux"));
    if linux {
        all.extend(variants);
    }
    all
}

fn table() -> &'static Map<String, Value> {
    static TABLE: OnceLock<Map<String, Value>> = OnceLock::new();
    TABLE.get_or_init(|| strings(lang()))
}

pub fn t(key: &str) -> String {
    table().get(key).and_then(Value::as_str).unwrap_or(key).to_string()
}

/// A message with its {placeholders} filled in.
pub fn tf(key: &str, vars: &[(&str, &dyn Display)]) -> String {
    let mut text = t(key);
    for (name, value) in vars {
        text = text.replace(&format!("{{{name}}}"), &value.to_string());
    }
    text
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    fn placeholders(s: &str) -> BTreeSet<String> {
        s.split('{').skip(1).filter_map(|p| p.split_once('}').map(|(n, _)| n.to_string())).collect()
    }

    #[test]
    fn every_language_has_every_message_with_the_same_placeholders() {
        let en = parse("en");
        assert!(en.len() > 100);
        for lang in LANGUAGES {
            let other = parse(lang);
            let missing: Vec<_> = en.keys().filter(|k| !other.contains_key(*k)).collect();
            let extra: Vec<_> = other.keys().filter(|k| !en.contains_key(*k)).collect();
            assert!(missing.is_empty() && extra.is_empty(), "{lang}: missing {missing:?}, extra {extra:?}");
            for (key, text) in &en {
                let theirs = other[key].as_str().unwrap_or("");
                assert!(!theirs.trim().is_empty(), "{lang}: {key} is empty");
                assert_eq!(placeholders(text.as_str().unwrap()), placeholders(theirs), "{lang}: {key}");
            }
        }
    }

    #[test]
    fn linux_wording_replaces_the_mac_wording_only_on_linux() {
        let en = parse("en");
        for key in en.keys().filter_map(|k| k.strip_suffix("@linux")) {
            assert!(en.contains_key(key), "{key}@linux has no base message");
        }
        let linux = strings_for("de", true);
        let mac = strings_for("de", false);
        assert!(linux.keys().chain(mac.keys()).all(|k| !k.ends_with("@linux")));
        assert!(linux["welcome.title"].as_str().unwrap().contains("Computer"));
        assert!(mac["welcome.title"].as_str().unwrap().contains("Mac"));
        for (key, text) in &linux {
            if en.contains_key(&format!("{key}@linux")) {
                assert!(!text.as_str().unwrap().contains("Mac"), "{key} still says Mac on Linux");
            }
        }
    }

    #[test]
    fn picks_the_first_preferred_language_it_speaks() {
        assert_eq!(detect(&["es-ES", "de-DE", "en"]), "de");
        assert_eq!(detect(&["zh-Hans-CN"]), "zh");
        assert_eq!(detect(&["pt_BR"]), "pt");
        assert_eq!(detect(&["\"ko-KR\","]), "ko");
        assert_eq!(detect(&["es", "ru"]), "en");
        assert_eq!(detect::<&str>(&[]), "en");
    }

    #[test]
    fn fills_placeholders() {
        assert_eq!(tf("setup.python_version", &[("version", &"3.11")]), "Python 3.11");
    }
}
