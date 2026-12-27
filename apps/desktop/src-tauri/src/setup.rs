//! Installing what the setup answers need. Every step can run again: it skips what's already
//! there, so "Try again" after a failure (or changing the setup later) is the same call.

use std::collections::HashMap;
use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use serde::Serialize;
use sha2::{Digest, Sha256};

use crate::i18n::{t, tf};
use crate::{log_file, port_open, quitting, Choices, Paths, OWN_OLLAMA_PORT, USER_OLLAMA};

const PYTHON: &str = "3.11";

struct Download {
    url: &'static str,
    sha256: &'static str,
    size: u64,
}

const UV_ARM: Download = Download {
    url: "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz",
    sha256: "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1",
    size: 14_761_448,
};
const UV_X64: Download = Download {
    url: "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-apple-darwin.tar.gz",
    sha256: "07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45",
    size: 15_500_000,
};
const NODE_ARM: Download = Download {
    url: "https://nodejs.org/dist/v22.23.4/node-v22.23.4-darwin-arm64.tar.gz",
    sha256: "c9e1dbc748b33ed2d14f42445191ecaf14c56259c7a9a26d0042c49ec2b66428",
    size: 49_996_369,
};
const NODE_X64: Download = Download {
    url: "https://nodejs.org/dist/v22.23.4/node-v22.23.4-darwin-x64.tar.gz",
    sha256: "efcc2b0db6f94bf53eddb038fe2b370277a042bd29e4f19b8f8e23598795b819",
    size: 52_000_000,
};
const UV_LINUX_ARM: Download = Download {
    url: "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-unknown-linux-gnu.tar.gz",
    sha256: "8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef",
    size: 16_372_297,
};
const UV_LINUX_X64: Download = Download {
    url: "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-unknown-linux-gnu.tar.gz",
    sha256: "5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9",
    size: 17_300_110,
};
const NODE_LINUX_ARM: Download = Download {
    url: "https://nodejs.org/dist/v22.23.4/node-v22.23.4-linux-arm64.tar.gz",
    sha256: "f7a1e486dbc8b286847815b477d4fb5e9fb963ed4489c3e1588853d685f589f9",
    size: 56_697_252,
};
const NODE_LINUX_X64: Download = Download {
    url: "https://nodejs.org/dist/v22.23.4/node-v22.23.4-linux-x64.tar.gz",
    sha256: "b8492284c76a54baf58d61668dd0e41ee0fc98adabf9503d30f05d08f55b4406",
    size: 56_807_066,
};
/// Only the Mac app brings its own Ollama. On Linux, where Ollama is a 1.8 GB download that
/// most people install from ollama.com anyway, the app uses the Ollama already on the computer.
const OLLAMA: Download = Download {
    url: "https://github.com/ollama/ollama/releases/download/v0.40.25/ollama-darwin.tgz",
    sha256: "156f23311c9c6fe4c103f9f8dcbb9333856993d670991ab77205cfe23eadd988",
    size: 195_338_844,
};

/// Text recognition data for scanned textbooks: English plus every study language.
const TESSDATA_COMMIT: &str = "87416418657359cb625c412a48b6e1d6d41c29bd";
const TESSDATA: &[(&str, &str, u64)] = &[
    ("eng", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2", 4_113_088),
    ("deu", "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d", 1_525_436),
    ("fra", "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca", 1_130_365),
    ("pol", "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2", 4_765_518),
    ("jpn", "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d", 2_471_260),
    ("nld", "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6", 6_050_296),
];

#[derive(Clone, Serialize)]
pub struct Step {
    pub id: &'static str,
    /// run | done | skip | fail
    pub state: &'static str,
    pub detail: String,
    /// 0..1 when the step can tell
    pub progress: Option<f64>,
}

pub type Emit<'a> = &'a dyn Fn(Step);

fn say(emit: Emit, id: &'static str, state: &'static str, detail: impl Into<String>, progress: Option<f64>) {
    emit(Step { id, state, detail: detail.into(), progress });
}

fn arm() -> bool {
    std::env::consts::ARCH == "aarch64"
}

pub const MAC: bool = cfg!(target_os = "macos");

fn uv_download() -> Download {
    match (MAC, arm()) {
        (true, true) => UV_ARM,
        (true, false) => UV_X64,
        (false, true) => UV_LINUX_ARM,
        (false, false) => UV_LINUX_X64,
    }
}

fn node_download() -> Download {
    match (MAC, arm()) {
        (true, true) => NODE_ARM,
        (true, false) => NODE_X64,
        (false, true) => NODE_LINUX_ARM,
        (false, false) => NODE_LINUX_X64,
    }
}

// ---------------------------------------------------------------------------------------------
// Downloads
// ---------------------------------------------------------------------------------------------

pub fn sha256_file(path: &Path) -> Result<String, String> {
    let mut file = fs::File::open(path).map_err(|e| e.to_string())?;
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = file.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hasher.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Downloads `url` to `dest` with curl, reporting progress, and checks its SHA-256.
fn download(url: &str, sha256: &str, size: u64, dest: &Path, id: &'static str, label: &str, emit: Emit) -> Result<(), String> {
    if dest.exists() && sha256_file(dest).ok().as_deref() == Some(sha256) {
        return Ok(());
    }
    if let Some(parent) = dest.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let part = dest.with_extension("part");
    let _ = fs::remove_file(&part);
    let mut child = Command::new("/usr/bin/curl")
        .args(["-fsSL", "--retry", "3", "--connect-timeout", "20", "-o"])
        .arg(&part)
        .arg(url)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Couldn't run curl: {e}"))?;
    loop {
        if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
            if !status.success() {
                let mut err = String::new();
                if let Some(mut s) = child.stderr.take() {
                    let _ = s.read_to_string(&mut err);
                }
                return Err(tf("setup.download_failed", &[("name", &label), ("error", &err.trim())]));
            }
            break;
        }
        if quitting() {
            let _ = child.kill();
            let _ = child.wait();
            return Err("DeepGlottt is closing".into());
        }
        let got = fs::metadata(&part).map(|m| m.len()).unwrap_or(0);
        let pct = (got as f64 / size.max(1) as f64).min(1.0);
        say(emit, id, "run", tf("setup.downloading", &[("name", &label), ("done", &(got / 1_000_000)), ("total", &(size / 1_000_000))]), Some(pct));
        std::thread::sleep(Duration::from_millis(400));
    }
    let got = sha256_file(&part)?;
    if got != sha256 {
        let _ = fs::remove_file(&part);
        return Err(tf("setup.damaged", &[("name", &label)]));
    }
    fs::rename(&part, dest).map_err(|e| e.to_string())
}

fn untar(archive: &Path, into: &Path, strip: u32) -> Result<(), String> {
    let _ = fs::remove_dir_all(into);
    fs::create_dir_all(into).map_err(|e| e.to_string())?;
    let status = Command::new("/usr/bin/tar")
        .arg("-xzf")
        .arg(archive)
        .arg("-C")
        .arg(into)
        .arg(format!("--strip-components={strip}"))
        .status()
        .map_err(|e| e.to_string())?;
    if status.success() {
        Ok(())
    } else {
        Err(format!("Couldn't unpack {}", archive.display()))
    }
}

// ---------------------------------------------------------------------------------------------
// Running installers with their output in a log
// ---------------------------------------------------------------------------------------------

fn last_line(path: &Path) -> String {
    let text = fs::read(path).unwrap_or_default();
    let tail = &text[text.len().saturating_sub(4000)..];
    String::from_utf8_lossy(tail)
        .split(['\n', '\r'])
        .map(str::trim)
        .filter(|l| !l.is_empty())
        .last()
        .unwrap_or("")
        .chars()
        .take(120)
        .collect()
}

/// The line that says what went wrong: the last "error" line near the end, else the last line.
fn error_line(path: &Path) -> String {
    let text = fs::read(path).unwrap_or_default();
    let tail = String::from_utf8_lossy(&text[text.len().saturating_sub(20000)..]).to_string();
    tail.lines()
        .map(str::trim)
        .filter(|l| l.to_ascii_lowercase().starts_with("error"))
        .last()
        .map(|l| l.chars().take(160).collect())
        .unwrap_or_else(|| last_line(path))
}

fn run_logged(paths: &Paths, cmd: &mut Command, id: &'static str, label: &str, emit: Emit) -> Result<(), String> {
    let log = paths.logs().join("setup.log");
    let _ = fs::create_dir_all(paths.logs());
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(&log) {
        let _ = writeln!(f, "\n$ {:?}", cmd);
    }
    let mut child = cmd
        .stdin(Stdio::null())
        .stdout(log_file(paths, "setup"))
        .stderr(log_file(paths, "setup"))
        .spawn()
        .map_err(|e| format!("{label}: {e}"))?;
    let start = Instant::now();
    loop {
        if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
            if status.success() {
                return Ok(());
            }
            return Err(tf("setup.failed", &[("task", &label), ("error", &error_line(&log))]));
        }
        if quitting() {
            let _ = child.kill();
            let _ = child.wait();
            return Err("DeepGlottt is closing".into());
        }
        let secs = start.elapsed().as_secs();
        let line = last_line(&log);
        say(emit, id, "run", format!("{label} ({}:{:02}) {line}", secs / 60, secs % 60), None);
        std::thread::sleep(Duration::from_millis(500));
    }
}

fn uv(paths: &Paths) -> Command {
    let mut cmd = Command::new(paths.uv());
    cmd.env("UV_PYTHON_INSTALL_DIR", paths.support.join("python"))
        .env("UV_CACHE_DIR", paths.support.join("cache/uv"))
        .env("UV_NO_CONFIG", "1")
        .env("NO_COLOR", "1");
    cmd
}

/// The app's requirement files, minus what the answers leave out. PyMuPDF is returned on its
/// own: it is installed without its optional extras, which DeepGlottt never uses.
pub fn requirements(payload: &Path, into: &Path, speech: bool) -> Result<String, String> {
    let source = payload.join("requirements");
    let _ = fs::remove_dir_all(into);
    copy_dir(&source, &into.join("requirements"))?;
    copy_file(&payload.join("requirements.txt"), &into.join("requirements.txt"))?;
    let languages = into.join("requirements/modules/languages.txt");
    let text = fs::read_to_string(&languages).map_err(|e| e.to_string())?;
    let mut pymupdf = String::new();
    let mut kept = Vec::new();
    for line in text.lines() {
        let name = line.trim().to_ascii_lowercase();
        if name.starts_with("pymupdf") {
            pymupdf = line.trim().to_string();
        } else if !speech && (name.starts_with("faster-whisper") || name.starts_with("av")) {
            continue;
        } else {
            kept.push(line);
        }
    }
    fs::write(&languages, kept.join("\n") + "\n").map_err(|e| e.to_string())?;
    Ok(if pymupdf.is_empty() { "PyMuPDF".into() } else { pymupdf })
}

/// Copies the content only: the app's own files are read-only, the copies must not be.
fn copy_file(from: &Path, to: &Path) -> Result<(), String> {
    let bytes = fs::read(from).map_err(|e| format!("{}: {e}", from.display()))?;
    fs::write(to, bytes).map_err(|e| format!("{}: {e}", to.display()))
}

fn copy_dir(from: &Path, to: &Path) -> Result<(), String> {
    fs::create_dir_all(to).map_err(|e| e.to_string())?;
    for entry in fs::read_dir(from).map_err(|e| format!("{}: {e}", from.display()))? {
        let entry = entry.map_err(|e| e.to_string())?;
        let target = to.join(entry.file_name());
        if entry.file_type().map_err(|e| e.to_string())?.is_dir() {
            copy_dir(&entry.path(), &target)?;
        } else {
            copy_file(&entry.path(), &target)?;
        }
    }
    Ok(())
}

// ---------------------------------------------------------------------------------------------
// Local AI
// ---------------------------------------------------------------------------------------------

pub fn spawn_ollama(paths: &Paths) -> Result<Child, String> {
    let mut child = Command::new(paths.ollama())
        .arg("serve")
        .env("OLLAMA_HOST", format!("127.0.0.1:{OWN_OLLAMA_PORT}"))
        .env("OLLAMA_MODELS", paths.support.join("models"))
        .stdin(Stdio::null())
        .stdout(log_file(paths, "ollama"))
        .stderr(log_file(paths, "ollama"))
        .spawn()
        .map_err(|e| tf("setup.ai_failed", &[("error", &e)]))?;
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(30) && !quitting() {
        if port_open(OWN_OLLAMA_PORT) {
            return Ok(child);
        }
        std::thread::sleep(Duration::from_millis(300));
    }
    let _ = child.kill(); // not up in time: don't leave it running unwatched
    let _ = child.wait();
    Err(t("setup.ai_slow"))
}

pub fn model_names(tags_json: &str) -> Vec<String> {
    serde_json::from_str::<serde_json::Value>(tags_json)
        .ok()
        .and_then(|v| v.get("models").and_then(|m| m.as_array()).cloned())
        .unwrap_or_default()
        .iter()
        .filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(String::from))
        .collect()
}

/// Pulls a model through Ollama's API, reporting how far along it is.
fn pull_model(port: u16, model: &str, emit: Emit) -> Result<(), String> {
    let body = serde_json::json!({ "model": model }).to_string();
    let mut child = Command::new("/usr/bin/curl")
        .args(["-sN", "-X", "POST", &format!("http://127.0.0.1:{port}/api/pull"), "-d", &body])
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| e.to_string())?;
    let mut out = child.stdout.take().ok_or("no output")?;
    let mut pending = String::new();
    let mut buf = [0u8; 8192];
    let mut last_error = None;
    let mut finished = false;
    loop {
        let n = out.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        if quitting() {
            let _ = child.kill();
            break;
        }
        pending.push_str(&String::from_utf8_lossy(&buf[..n]));
        while let Some(pos) = pending.find('\n') {
            let line: String = pending.drain(..=pos).collect();
            let Ok(v) = serde_json::from_str::<serde_json::Value>(line.trim()) else { continue };
            if let Some(err) = v.get("error").and_then(|e| e.as_str()) {
                last_error = Some(err.to_string());
            }
            let status = v.get("status").and_then(|s| s.as_str()).unwrap_or("");
            finished = finished || status == "success";
            let total = v.get("total").and_then(|t| t.as_f64()).unwrap_or(0.0);
            let done = v.get("completed").and_then(|t| t.as_f64()).unwrap_or(0.0);
            if total > 0.0 {
                say(emit, "ai", "run", tf("setup.downloading_gb", &[("name", &model), ("done", &format!("{:.1}", done / 1e9)), ("total", &format!("{:.1}", total / 1e9))]), Some(done / total));
            } else if !status.is_empty() {
                say(emit, "ai", "run", format!("{model}: {status}"), None);
            }
        }
    }
    let _ = child.wait();
    match last_error {
        Some(err) => Err(tf("setup.model_failed", &[("model", &model), ("error", &err)])),
        // The connection ended without Ollama saying it was done.
        None if !finished => Err(tf("setup.model_failed", &[("model", &model), ("error", &t("setup.interrupted"))])),
        None => Ok(()),
    }
}

// ---------------------------------------------------------------------------------------------
// Cloud keys
// ---------------------------------------------------------------------------------------------

pub fn default_base_url(provider: &str) -> &'static str {
    match provider {
        "openai" => "https://api.openai.com/v1",
        "anthropic" => "https://api.anthropic.com/v1",
        "gemini" => "https://generativelanguage.googleapis.com/v1beta/openai/",
        "openrouter" => "https://openrouter.ai/api/v1",
        "mistral" => "https://api.mistral.ai/v1",
        "deepseek" => "https://api.deepseek.com",
        "xai" => "https://api.x.ai/v1",
        "groq" => "https://api.groq.com/openai/v1",
        _ => "",
    }
}

pub fn parse_model_ids(json: &str) -> Vec<String> {
    let value: serde_json::Value = serde_json::from_str(json).unwrap_or_default();
    let mut ids: Vec<String> = value
        .get("data")
        .or_else(|| value.get("models"))
        .and_then(|d| d.as_array())
        .cloned()
        .unwrap_or_default()
        .iter()
        .filter_map(|m| m.get("id").or_else(|| m.get("name")).and_then(|i| i.as_str()))
        .map(|id| id.trim_start_matches("models/").to_string())
        .collect();
    ids.sort();
    ids.dedup();
    ids
}

/// One GET with the key as a header, given to curl on its standard input so it never shows on the
/// command line. Returns (HTTP status, body, curl's error text).
fn get_with_key(url: &str, provider: &str, key: &str) -> Result<(String, String, String), String> {
    let quote = |s: &str| s.replace('\\', "\\\\").replace('"', "\\\"");
    let mut config = format!("url = \"{}\"\nsilent\nshow-error\nmax-time = 20\nwrite-out = \"\\n%{{http_code}}\"\n", quote(url));
    if provider == "anthropic" {
        config += &format!("header = \"x-api-key: {}\"\nheader = \"anthropic-version: 2023-06-01\"\n", quote(key));
    } else {
        config += &format!("header = \"Authorization: Bearer {}\"\n", quote(key));
    }
    let mut child = Command::new("/usr/bin/curl")
        .args(["-K", "-"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| e.to_string())?;
    child.stdin.take().ok_or("no stdin")?.write_all(config.as_bytes()).map_err(|e| e.to_string())?;
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    let (body, code) = text.rsplit_once('\n').unwrap_or(("", "000"));
    Ok((code.trim().to_string(), body.to_string(), String::from_utf8_lossy(&out.stderr).trim().to_string()))
}

/// The provider's own words from an error body ({"error":{"message":…}}, also inside a list).
pub fn provider_message(body: &str) -> Option<String> {
    let value: serde_json::Value = serde_json::from_str(body).ok()?;
    let value = value.as_array().and_then(|a| a.first().cloned()).unwrap_or(value);
    let error = value.get("error")?;
    let message = error.get("message").and_then(|m| m.as_str()).or_else(|| error.as_str())?;
    Some(message.chars().take(200).collect())
}

fn key_error(code: &str, body: &str, base: &str, curl_error: &str) -> String {
    let said = provider_message(body);
    let rejected = matches!(code, "401" | "403")
        || said.as_deref().map(|m| m.to_lowercase().contains("key")).unwrap_or(false);
    match (code, rejected) {
        (_, true) => t("key.rejected"),
        ("000", _) => tf("key.unreachable", &[("address", &base), ("error", &curl_error)]).trim_end().to_string(),
        _ => match said {
            Some(message) => tf("key.error_said", &[("code", &code), ("message", &message)]),
            None => tf("key.error", &[("code", &code)]),
        },
    }
}

/// Asks the provider which models this key can use; that also proves the key works.
pub fn list_cloud_models(provider: &str, base_url: &str, key: &str) -> Result<Vec<String>, String> {
    let base = if base_url.trim().is_empty() { default_base_url(provider) } else { base_url.trim() };
    if base.is_empty() {
        return Err(t("key.need_address"));
    }
    let key = key.trim();
    if key.is_empty() {
        return Err(t("key.need_key"));
    }
    let base = base.trim_end_matches('/');
    // OpenRouter lists its models to anyone: ask about the key itself first.
    if provider == "openrouter" {
        let (code, body, err) = get_with_key(&format!("{base}/key"), provider, key)?;
        if code != "200" {
            return Err(key_error(&code, &body, base, &err));
        }
    }
    let (code, body, err) = get_with_key(&format!("{base}/models"), provider, key)?;
    if code != "200" {
        return Err(key_error(&code, &body, base, &err));
    }
    let ids = parse_model_ids(&body);
    if ids.is_empty() {
        return Err(t("key.no_models"));
    }
    Ok(ids)
}

// ---------------------------------------------------------------------------------------------
// The server's environment and the whole setup
// ---------------------------------------------------------------------------------------------

pub fn backend_env(paths: &Paths, choices: &Choices) -> HashMap<String, String> {
    let s = |p: PathBuf| p.to_string_lossy().to_string();
    let home_dir = std::env::var("HOME").unwrap_or_default();
    let path = format!(
        "{}:{home_dir}/.local/bin:{home_dir}/.claude/local:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        s(paths.tools().join("node/bin"))
    );
    HashMap::from([
        ("DEEPGLOTTT_HOME".into(), s(paths.home())),
        ("PYTHONPATH".into(), s(paths.payload.clone())),
        ("PYTHONPYCACHEPREFIX".into(), s(paths.support.join("cache/python"))),
        ("PYTHONUNBUFFERED".into(), "1".into()),
        ("TESSDATA_PREFIX".into(), s(paths.support.join("tessdata"))),
        ("HF_HOME".into(), s(paths.support.join("cache/huggingface"))),
        ("DEEPGLOTTT_TUTOR_DEFAULT".into(), choices.tutor_mode().into()),
        ("DEEPGLOTTT_DESKTOP".into(), "1".into()),
        ("PATH".into(), path),
    ])
}

/// What the app's requirement files ask for, as one hash.
pub fn packages_fingerprint(payload: &Path) -> String {
    fn walk(dir: &Path, into: &mut Vec<PathBuf>) {
        for entry in fs::read_dir(dir).into_iter().flatten().flatten() {
            let path = entry.path();
            if path.is_dir() {
                walk(&path, into);
            } else {
                into.push(path);
            }
        }
    }
    let mut files = vec![payload.join("requirements.txt")];
    walk(&payload.join("requirements"), &mut files);
    files.sort();
    let mut hasher = Sha256::new();
    for file in files {
        hasher.update(fs::read(file).unwrap_or_default());
    }
    hasher.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

/// DeepGlottt's packages (speech recognition and the Claude connector only when chosen).
pub fn install_packages(paths: &Paths, choices: &Choices, had_speech: bool, emit: Emit) -> Result<(), String> {
    let build = paths.support.join("build");
    let pymupdf = requirements(&paths.payload, &build, choices.speech)?;
    let python = paths.venv_python();
    let mut cmd = uv(paths);
    // Ready-built packages only: a learner's Mac has no compilers, and some packages have
    // stopped publishing Intel builds of their newest release (uv then takes an older one).
    cmd.args(["pip", "install", "--only-binary", ":all:", "--python"]).arg(&python).arg("-r").arg(build.join("requirements.txt"));
    run_logged(paths, &mut cmd, "packages", &t("setup.packages"), emit)?;
    let mut cmd = uv(paths);
    cmd.args(["pip", "install", "--no-deps", "--only-binary", ":all:", "--python"]).arg(&python).arg(&pymupdf);
    run_logged(paths, &mut cmd, "packages", &t("setup.pdf"), emit)?;
    if choices.ai == "claude" {
        let mut cmd = uv(paths);
        cmd.args(["pip", "install", "--only-binary", ":all:", "--python"]).arg(&python).arg("claude-agent-sdk>=0.2.174,<0.3");
        run_logged(paths, &mut cmd, "packages", &t("setup.claude"), emit)?;
    }
    if !choices.speech && had_speech {
        let mut cmd = uv(paths);
        cmd.args(["pip", "uninstall", "--python"]).arg(&python).args(["faster-whisper", "ctranslate2", "av"]);
        run_logged(paths, &mut cmd, "packages", &t("setup.remove_speech"), emit)?;
    }
    Ok(())
}

pub fn run(paths: &Paths, previous: &Choices, mut choices: Choices, key: &str, emit: Emit) -> Result<(), String> {
    let step = |id: &'static str, result: Result<String, String>| -> Result<(), String> {
        match result {
            Ok(detail) => {
                say(emit, id, "done", detail, Some(1.0));
                Ok(())
            }
            Err(e) => {
                say(emit, id, "fail", e.clone(), None);
                Err(e)
            }
        }
    };
    fs::create_dir_all(paths.tools()).map_err(|e| e.to_string())?;
    fs::create_dir_all(paths.home()).map_err(|e| e.to_string())?;
    let downloads = paths.support.join("downloads");

    // 1. uv: fetches Python and the packages.
    step("tools", (|| {
        if paths.uv().exists() {
            return Ok(t("setup.ready"));
        }
        let d = uv_download();
        let archive = downloads.join("uv.tar.gz");
        download(d.url, d.sha256, d.size, &archive, "tools", &t("setup.installer"), emit)?;
        let unpacked = paths.tools().join("uv-dist");
        untar(&archive, &unpacked, 1)?;
        fs::rename(unpacked.join("uv"), paths.uv()).map_err(|e| e.to_string())?;
        let _ = fs::remove_dir_all(unpacked);
        let _ = fs::remove_file(archive);
        Ok(t("setup.ready"))
    })())?;

    // 2. Python
    step("python", (|| {
        if !paths.venv_python().exists() {
            let mut cmd = uv(paths);
            cmd.args(["venv", "--python", PYTHON]).arg(paths.support.join("venv"));
            run_logged(paths, &mut cmd, "python", &t("setup.get_python"), emit)?;
        }
        Ok(tf("setup.python_version", &[("version", &PYTHON)]))
    })())?;

    // 3. DeepGlottt's packages (speech recognition and the Claude connector only when chosen)
    step("packages", (|| {
        install_packages(paths, &choices, previous.speech, emit)?;
        choices.packages = packages_fingerprint(&paths.payload);
        Ok(t(if choices.speech { "setup.installed_speech" } else { "setup.installed" }))
    })())?;

    // 4. Node.js runs the web interface.
    step("node", (|| {
        if !paths.node().exists() {
            let d = node_download();
            let archive = downloads.join("node.tar.gz");
            download(d.url, d.sha256, d.size, &archive, "node", "Node.js", emit)?;
            untar(&archive, &paths.tools().join("node"), 1)?;
            let _ = fs::remove_file(archive);
        }
        Ok(t("setup.ready"))
    })())?;

    // 5. Reading scanned textbooks
    step("ocr", (|| {
        let dir = paths.support.join("tessdata");
        for (i, (code, sha, size)) in TESSDATA.iter().enumerate() {
            let url = format!("https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{TESSDATA_COMMIT}/{code}.traineddata");
            download(&url, sha, *size, &dir.join(format!("{code}.traineddata")), "ocr", &t("setup.ocr"), emit)?;
            say(emit, "ocr", "run", t("setup.ocr"), Some((i + 1) as f64 / TESSDATA.len() as f64));
        }
        Ok(t("setup.ready"))
    })())?;

    // 6. The local AI
    step("ai", (|| {
        if choices.ai != "local" {
            return Ok(t("setup.not_needed"));
        }
        if choices.user_ollama || !MAC {
            choices.user_ollama = true;
            choices.base_url = format!("{USER_OLLAMA}/v1");
            let models = crate::http_local("GET", 11434, "/api/tags", None)
                .map(|(_, b)| model_names(&b))
                .ok_or_else(|| t("setup.their_ollama_off"))?;
            if !models.iter().any(|m| m == &choices.model || m == &format!("{}:latest", choices.model)) {
                pull_model(11434, &choices.model, emit)?;
            }
            return Ok(tf("setup.in_their_ollama", &[("model", &choices.model)]));
        }
        choices.base_url = format!("http://127.0.0.1:{OWN_OLLAMA_PORT}/v1");
        if !paths.ollama().exists() {
            let archive = downloads.join("ollama.tgz");
            download(OLLAMA.url, OLLAMA.sha256, OLLAMA.size, &archive, "ai", "Ollama", emit)?;
            untar(&archive, &paths.tools().join("ollama"), 0)?;
            let _ = fs::remove_file(archive);
        }
        let mut own = None;
        if !port_open(OWN_OLLAMA_PORT) {
            own = Some(spawn_ollama(paths)?);
        }
        let result = pull_model(OWN_OLLAMA_PORT, &choices.model, emit);
        if let Some(mut child) = own {
            let _ = child.kill();
            let _ = child.wait();
        }
        result?;
        Ok(tf("setup.on_this_mac", &[("model", &choices.model)]))
    })())?;

    // 7. Tell DeepGlottt which AI to use.
    step("configure", (|| {
        let keep_key = choices.ai == "cloud" && key.trim().is_empty();
        if keep_key && (previous.ai != "cloud" || previous.provider != choices.provider) {
            return Err(t("setup.need_key"));
        }
        if !keep_key {
            let mut cmd = Command::new(paths.venv_python());
            cmd.arg(paths.payload.join("desktop/configure.py"))
                .arg("--home")
                .arg(paths.home())
                .args(["--ai", &choices.ai, "--provider", &choices.provider, "--base-url", &choices.base_url, "--model", &choices.model])
                .args(["--language", crate::i18n::lang()])
                .envs(backend_env(paths, &choices))
                .env("DEEPGLOTTT_SETUP_KEY", key.trim())
                .current_dir(paths.home());
            run_logged(paths, &mut cmd, "configure", &t("setup.save"), emit)?;
        }
        Ok(t("setup.saved"))
    })())?;

    if previous.done && previous.tutor_mode() != choices.tutor_mode() {
        choices.pending_tutor_mode = Some(choices.tutor_mode().to_string());
    }
    choices.backend_port = previous.backend_port;
    choices.web_port = previous.web_port;
    choices.done = true;
    let _ = fs::remove_dir_all(downloads);
    paths.save(&choices)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("dg-desktop-test-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    fn payload(name: &str) -> PathBuf {
        let p = temp(&format!("payload-{name}"));
        fs::create_dir_all(p.join("requirements/modules")).unwrap();
        fs::write(p.join("requirements.txt"), "-r requirements/full.txt\n").unwrap();
        fs::write(p.join("requirements/full.txt"), "-r modules/languages.txt\n").unwrap();
        fs::write(
            p.join("requirements/modules/languages.txt"),
            "fsrs>=6\nPyMuPDF>=1.26.0\nfaster-whisper>=1.1,<2.0\nav>=12,<16\nzstandard>=0.22\n",
        )
        .unwrap();
        p
    }

    fn read_only(dir: &Path) {
        for entry in fs::read_dir(dir).unwrap() {
            let path = entry.unwrap().path();
            if path.is_dir() {
                read_only(&path);
            } else {
                let mut perms = fs::metadata(&path).unwrap().permissions();
                perms.set_readonly(true);
                fs::set_permissions(&path, perms).unwrap();
            }
        }
    }

    #[test]
    fn requirements_drop_speech_when_not_chosen() {
        let p = payload("off");
        read_only(&p);
        let out = temp("req-off");
        let pymupdf = requirements(&p, &out, false).unwrap();
        assert_eq!(pymupdf, "PyMuPDF>=1.26.0");
        let text = fs::read_to_string(out.join("requirements/modules/languages.txt")).unwrap();
        assert_eq!(text, "fsrs>=6\nzstandard>=0.22\n");
        assert!(out.join("requirements.txt").exists());
    }

    #[test]
    fn requirements_keep_speech_when_chosen() {
        let p = payload("on");
        let out = temp("req-on");
        requirements(&p, &out, true).unwrap();
        let text = fs::read_to_string(out.join("requirements/modules/languages.txt")).unwrap();
        assert!(text.contains("faster-whisper") && text.contains("av>=12"));
        assert!(!text.contains("PyMuPDF"));
    }

    #[test]
    fn packages_fingerprint_changes_with_the_requirements() {
        let p = payload("print");
        let before = packages_fingerprint(&p);
        assert_eq!(before, packages_fingerprint(&p));
        fs::write(p.join("requirements/modules/languages.txt"), "fsrs>=7\n").unwrap();
        assert_ne!(before, packages_fingerprint(&p));
    }

    #[test]
    fn model_lists_from_providers() {
        let openai = r#"{"data":[{"id":"b-model"},{"id":"a-model"},{"id":"a-model"}]}"#;
        assert_eq!(parse_model_ids(openai), vec!["a-model", "b-model"]);
        let gemini = r#"{"data":[{"id":"models/gemini-x"}]}"#;
        assert_eq!(parse_model_ids(gemini), vec!["gemini-x"]);
        assert!(parse_model_ids("not json").is_empty());
        let tags = r#"{"models":[{"name":"gemma4:12b"},{"name":"qwen3:4b"}]}"#;
        assert_eq!(model_names(tags), vec!["gemma4:12b", "qwen3:4b"]);
    }

    #[test]
    fn provider_errors_are_explained() {
        let gemini = r#"[{"error":{"code":400,"message":"API key not valid. Please pass a valid API key.","status":"INVALID_ARGUMENT"}}]"#;
        assert_eq!(key_error("400", gemini, "x", ""), "The provider didn't accept this key.");
        assert_eq!(key_error("401", "", "x", ""), "The provider didn't accept this key.");
        let other = r#"{"error":{"message":"Rate limited"}}"#;
        assert_eq!(key_error("429", other, "x", ""), "The provider answered with an error (429): Rate limited");
        assert!(key_error("000", "", "https://h", "timeout").starts_with("Couldn't reach https://h"));
    }

    #[test]
    fn failures_name_the_error_not_the_hint() {
        let dir = std::env::temp_dir().join(format!("dg-desktop-errline-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let log = dir.join("setup.log");
        fs::write(&log, "Resolved 90 packages\nerror: Failed to build `cryptography==51.0.1`\n  cause: build failed\nhint: Build failures usually indicate a problem\n").unwrap();
        assert_eq!(error_line(&log), "error: Failed to build `cryptography==51.0.1`");
        fs::write(&log, "something odd\nlast words\n").unwrap();
        assert_eq!(error_line(&log), "last words");
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn checksums() {
        let dir = temp("sha");
        let f = dir.join("x");
        fs::write(&f, "abc").unwrap();
        assert_eq!(sha256_file(&f).unwrap(), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    }

    #[test]
    fn tutor_mode_follows_the_ai() {
        let mut c = Choices::default();
        assert_eq!(c.tutor_mode(), "off");
        c.ai = "cloud".into();
        assert_eq!(c.tutor_mode(), "model");
        c.ai = "none".into();
        assert_eq!(c.tutor_mode(), "off");
    }
}
