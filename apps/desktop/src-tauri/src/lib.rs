//! DeepGlottt for Mac.
//!
//! The app bundle carries the DeepGlottt code and the built web interface. The first launch asks a
//! few questions, then downloads only what those answers need into
//! ~/Library/Application Support/DeepGlottt: a Python runtime and packages, Node.js, the text
//! recognition data for textbook scans and, when chosen, a local AI. Later launches start the
//! server and the web interface on this Mac and show them in the window.

pub mod i18n;
pub mod setup;

use i18n::{t, tf};

use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream, ToSocketAddrs};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
#[cfg(target_os = "macos")]
use tauri::menu::AboutMetadata;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::webview::DownloadEvent;
use tauri::{AppHandle, Emitter, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

pub const OWN_OLLAMA_PORT: u16 = 11439;
pub const USER_OLLAMA: &str = "http://127.0.0.1:11434";

/// Set when the app is closing: anything still starting or installing stops, and stops what it
/// started, instead of leaving a server or a local AI running with no app.
pub static QUITTING: AtomicBool = AtomicBool::new(false);

pub fn quitting() -> bool {
    QUITTING.load(Ordering::SeqCst)
}

/// What the learner chose in the setup screens. The cloud key is not kept here: it lives only in
/// the app's model settings, which DeepGlottt's own Settings page manages.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Choices {
    pub done: bool,
    /// local | cloud | claude | none
    pub ai: String,
    pub provider: String,
    pub base_url: String,
    pub model: String,
    /// Local AI through an Ollama this Mac already runs, instead of our own copy.
    pub user_ollama: bool,
    pub speech: bool,
    pub phone: bool,
    pub backend_port: u16,
    pub web_port: u16,
    /// Fingerprint of the packages installed, to notice an app update that needs others.
    pub packages: String,
    /// A tutor mode to hand the app once it's up (set when the AI choice changes).
    pub pending_tutor_mode: Option<String>,
}

impl Choices {
    pub fn tutor_mode(&self) -> &'static str {
        if self.ai == "none" || self.ai.is_empty() {
            "off"
        } else {
            "model"
        }
    }
}

pub struct Paths {
    /// ~/Library/Application Support/DeepGlottt (DEEPGLOTTT_DESKTOP_DIR overrides it for tests)
    pub support: PathBuf,
    /// The bundled DeepGlottt code and web build (Contents/Resources/app)
    pub payload: PathBuf,
}

impl Paths {
    pub fn tools(&self) -> PathBuf {
        self.support.join("tools")
    }
    pub fn venv_python(&self) -> PathBuf {
        self.support.join("venv/bin/python")
    }
    pub fn node(&self) -> PathBuf {
        self.tools().join("node/bin/node")
    }
    pub fn uv(&self) -> PathBuf {
        self.tools().join("uv")
    }
    pub fn ollama(&self) -> PathBuf {
        self.tools().join("ollama/ollama")
    }
    pub fn home(&self) -> PathBuf {
        self.support.join("home")
    }
    pub fn logs(&self) -> PathBuf {
        self.support.join("logs")
    }
    pub fn choices_file(&self) -> PathBuf {
        self.support.join("setup.json")
    }
    pub fn load(&self) -> Choices {
        fs::read_to_string(self.choices_file())
            .ok()
            .and_then(|t| serde_json::from_str(&t).ok())
            .unwrap_or_default()
    }
    pub fn save(&self, choices: &Choices) -> Result<(), String> {
        fs::create_dir_all(&self.support).map_err(|e| e.to_string())?;
        let text = serde_json::to_string_pretty(choices).map_err(|e| e.to_string())?;
        fs::write(self.choices_file(), text).map_err(|e| e.to_string())
    }
}

fn paths(app: &AppHandle) -> Paths {
    let support = std::env::var_os("DEEPGLOTTT_DESKTOP_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            app.path()
                .app_data_dir()
                .ok()
                .and_then(|p| p.parent().map(|d| d.join("DeepGlottt")))
                .unwrap_or_else(|| PathBuf::from("/tmp/DeepGlottt"))
        });
    let payload = std::env::var_os("DEEPGLOTTT_DESKTOP_PAYLOAD")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            app.path()
                .resource_dir()
                .map(|r| r.join("app"))
                .unwrap_or_default()
        });
    Paths { support, payload }
}

/// The running server, web interface and (when it's ours) Ollama.
#[derive(Default)]
struct Services {
    children: Vec<(String, Child)>,
    url: Option<String>,
}

#[derive(Default)]
struct AppState {
    services: Mutex<Services>,
    installing: Mutex<bool>,
    /// Held while services start or an installation runs: never two at once, and closing the
    /// app waits for it to clean up.
    working: Mutex<()>,
}

// ---------------------------------------------------------------------------------------------
// Small helpers shared with setup.rs
// ---------------------------------------------------------------------------------------------

pub fn port_open(port: u16) -> bool {
    let addr = ("127.0.0.1", port).to_socket_addrs().ok().and_then(|mut a| a.next());
    addr.map(|a| TcpStream::connect_timeout(&a, Duration::from_millis(300)).is_ok())
        .unwrap_or(false)
}

fn port_free(port: u16) -> bool {
    TcpListener::bind(("0.0.0.0", port)).is_ok() && !port_open(port)
}

/// The preferred port if it's free, otherwise the next free one after it.
pub fn pick_port(preferred: u16) -> u16 {
    (preferred..preferred.saturating_add(200))
        .find(|p| port_free(*p))
        .unwrap_or(preferred)
}

/// One plain HTTP/1.1 request to a local service; returns (status, body).
pub fn http_local(method: &str, port: u16, path: &str, body: Option<&str>) -> Option<(u16, String)> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).ok()?;
    stream.set_read_timeout(Some(Duration::from_secs(20))).ok()?;
    let body = body.unwrap_or("");
    let request = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}",
        body.len()
    );
    stream.write_all(request.as_bytes()).ok()?;
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).ok()?;
    let text = String::from_utf8_lossy(&raw).to_string();
    let status = text.split_whitespace().nth(1)?.parse().ok()?;
    let body = text.split_once("\r\n\r\n").map(|(_, b)| b.to_string()).unwrap_or_default();
    Some((status, body))
}

fn wait_for(port: u16, path: &str, timeout: Duration, ok: impl Fn(u16) -> bool) -> bool {
    let start = Instant::now();
    while start.elapsed() < timeout && !quitting() {
        if let Some((status, _)) = http_local("GET", port, path, None) {
            if ok(status) {
                return true;
            }
        }
        std::thread::sleep(Duration::from_millis(400));
    }
    false
}

pub fn log_file(paths: &Paths, name: &str) -> Stdio {
    let _ = fs::create_dir_all(paths.logs());
    fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(paths.logs().join(format!("{name}.log")))
        .map(Stdio::from)
        .unwrap_or_else(|_| Stdio::null())
}

/// This computer's address on the home network (what a phone types), if it has one.
#[cfg(not(target_os = "macos"))]
fn lan_ip() -> Option<String> {
    // Connecting a UDP socket sends nothing; it only picks the address the route would use.
    let socket = std::net::UdpSocket::bind("0.0.0.0:0").ok()?;
    socket.connect("10.254.254.254:9").ok()?;
    let ip = socket.local_addr().ok()?.ip();
    (!ip.is_loopback() && !ip.is_unspecified()).then(|| ip.to_string())
}

#[cfg(target_os = "macos")]
fn lan_ip() -> Option<String> {
    for iface in ["en0", "en1", "en2"] {
        if let Ok(out) = Command::new("/usr/sbin/ipconfig").args(["getifaddr", iface]).output() {
            let ip = String::from_utf8_lossy(&out.stdout).trim().to_string();
            if !ip.is_empty() {
                return Some(ip);
            }
        }
    }
    None
}

fn stop_child(name: &str, child: &mut Child) {
    let pid = child.id() as i32;
    unsafe {
        libc::kill(pid, libc::SIGTERM);
    }
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(5) {
        if let Ok(Some(_)) = child.try_wait() {
            return;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    eprintln!("{name} did not stop; killing it");
    let _ = child.kill();
    let _ = child.wait();
}

fn stop_services(state: &AppState) {
    let mut services = state.services.lock().unwrap();
    // The web interface first, the server next, the model last.
    while let Some((name, mut child)) = services.children.pop() {
        stop_child(&name, &mut child);
    }
    services.url = None;
}

// ---------------------------------------------------------------------------------------------
// Starting DeepGlottt
// ---------------------------------------------------------------------------------------------

fn start_services(app: &AppHandle) -> Result<String, String> {
    let state = app.state::<AppState>();
    let _working = state.working.lock().unwrap();
    if let Some(url) = state.services.lock().unwrap().url.clone() {
        return Ok(url);
    }
    let (children, url) = launch(&paths(app))?;
    let mut services = state.services.lock().unwrap();
    services.children = children;
    services.url = Some(url.clone());
    Ok(url)
}

pub fn stop_all(children: &mut Vec<(String, Child)>) {
    while let Some((name, mut child)) = children.pop() {
        stop_child(&name, &mut child);
    }
}

/// Starts (our Ollama,) the server and the web interface; returns them and the app's address.
pub fn launch(paths: &Paths) -> Result<(Vec<(String, Child)>, String), String> {
    let mut choices = paths.load();
    if !choices.done {
        return Err(t("run.not_set_up"));
    }
    // An updated app may need other packages than the ones installed at setup. If that fails
    // (no internet), the old ones usually still work: start anyway and try again next time.
    let wanted = setup::packages_fingerprint(&paths.payload);
    if choices.packages != wanted && setup::install_packages(paths, &choices, false, &|_| {}).is_ok() {
        choices.packages = wanted;
        paths.save(&choices)?;
    }
    let mut started: Vec<(String, Child)> = Vec::new();
    let fail = |started: &mut Vec<(String, Child)>, message: String| {
        stop_all(started);
        Err(message)
    };

    // 1. Our own Ollama, when local AI runs on our copy.
    if choices.ai == "local" && !choices.user_ollama && !port_open(OWN_OLLAMA_PORT) {
        match setup::spawn_ollama(paths) {
            Ok(child) => started.push(("ollama".into(), child)),
            Err(e) => return fail(&mut started, e),
        }
    }

    // 2. The server, on this Mac only.
    if choices.backend_port == 0 || !port_free(choices.backend_port) {
        choices.backend_port = pick_port(if choices.backend_port == 0 { 8606 } else { choices.backend_port });
    }
    if choices.web_port == 0 || !port_free(choices.web_port) {
        choices.web_port = pick_port(if choices.web_port == 0 { 3806 } else { choices.web_port });
    }
    paths.save(&choices)?;
    let backend = Command::new(paths.venv_python())
        .args([
            "-m",
            "uvicorn",
            "deepglottt.api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            &choices.backend_port.to_string(),
            "--no-access-log",
            "--timeout-keep-alive",
            "300",
        ])
        .current_dir(paths.home())
        .envs(setup::backend_env(paths, &choices))
        .stdout(log_file(paths, "server"))
        .stderr(log_file(paths, "server"))
        .spawn();
    match backend {
        Ok(child) => started.push(("server".into(), child)),
        Err(e) => return fail(&mut started, tf("run.server_failed", &[("error", &e)])),
    }

    // 3. The web interface; reachable from the home network only when phones were allowed.
    let web_dir = paths.payload.join("web");
    let web = Command::new(paths.node())
        .arg(web_dir.join("server.js"))
        .current_dir(&web_dir)
        .env("PORT", choices.web_port.to_string())
        .env("HOSTNAME", if choices.phone { "0.0.0.0" } else { "127.0.0.1" })
        .env("NODE_ENV", "production")
        .env("NEXT_TELEMETRY_DISABLED", "1")
        .env("DEEPGLOTTT_API_BASE_URL", format!("http://127.0.0.1:{}", choices.backend_port))
        .stdout(log_file(paths, "web"))
        .stderr(log_file(paths, "web"))
        .spawn();
    match web {
        Ok(child) => started.push(("web".into(), child)),
        Err(e) => return fail(&mut started, tf("run.web_failed", &[("error", &e)])),
    }

    let server_up = wait_for(choices.backend_port, "/api/languages/ai-status", Duration::from_secs(180), |s| s == 200);
    let web_up = server_up && wait_for(choices.web_port, "/languages", Duration::from_secs(60), |s| s < 500);
    if !web_up {
        let which = if server_up { "run.web_down" } else { "run.server_down" };
        return fail(&mut started, tf(which, &[("path", &paths.logs().display())]));
    }

    if let Some(mode) = choices.pending_tutor_mode.take() {
        let body = format!("{{\"mode\":\"{mode}\"}}");
        if matches!(http_local("PUT", choices.backend_port, "/api/languages/ai-tutor", Some(&body)), Some((s, _)) if s < 300) {
            paths.save(&choices)?;
        }
    }

    let url = format!("http://127.0.0.1:{}/languages", choices.web_port);
    Ok((started, url))
}

// ---------------------------------------------------------------------------------------------
// Commands for the setup screens
// ---------------------------------------------------------------------------------------------

#[derive(Serialize)]
struct Machine {
    memory_gb: u64,
    arch: String,
    /// macos | linux
    os: String,
    /// Models in an Ollama this Mac already runs (None when there's none).
    user_ollama_models: Option<Vec<String>>,
    claude_signed_in: bool,
    choices: Choices,
    version: String,
    /// The language of the app's own screens.
    lang: String,
}

#[cfg(target_os = "macos")]
fn memory_bytes() -> Option<u64> {
    let out = Command::new("/usr/sbin/sysctl").args(["-n", "hw.memsize"]).output().ok()?;
    String::from_utf8_lossy(&out.stdout).trim().parse().ok()
}

#[cfg(not(target_os = "macos"))]
fn memory_bytes() -> Option<u64> {
    let info = fs::read_to_string("/proc/meminfo").ok()?;
    let kb: u64 = info.lines().find(|l| l.starts_with("MemTotal:"))?.split_whitespace().nth(1)?.parse().ok()?;
    Some(kb * 1024)
}

#[tauri::command]
fn machine(app: AppHandle) -> Machine {
    let paths = paths(&app);
    let memory_gb = memory_bytes().map(|b| (b + (1 << 29)) / (1 << 30)).unwrap_or(8);
    let user_ollama_models = http_local("GET", 11434, "/api/tags", None)
        .filter(|(s, _)| *s == 200)
        .map(|(_, body)| setup::model_names(&body));
    let claude_signed_in = std::env::var_os("HOME")
        .map(|h| Path::new(&h).join(".claude").is_dir())
        .unwrap_or(false);
    Machine {
        memory_gb,
        arch: std::env::consts::ARCH.into(),
        os: std::env::consts::OS.into(),
        user_ollama_models,
        claude_signed_in,
        choices: paths.load(),
        version: app.package_info().version.to_string(),
        lang: i18n::lang().into(),
    }
}

/// The setup screens' words, in the Mac's language.
#[tauri::command]
fn messages() -> serde_json::Map<String, serde_json::Value> {
    i18n::strings(i18n::lang())
}

#[tauri::command]
async fn check_key(provider: String, base_url: String, key: String) -> Result<Vec<String>, String> {
    tauri::async_runtime::spawn_blocking(move || setup::list_cloud_models(&provider, &base_url, &key))
        .await
        .map_err(|e| e.to_string())?
}

#[derive(Deserialize)]
struct InstallRequest {
    choices: Choices,
    /// The cloud key, when one was typed (empty keeps the saved one).
    #[serde(default)]
    key: String,
}

#[tauri::command]
fn install(app: AppHandle, request: InstallRequest) -> Result<(), String> {
    let state = app.state::<AppState>();
    {
        let mut busy = state.installing.lock().unwrap();
        if *busy {
            return Err(t("run.busy"));
        }
        *busy = true;
    }
    std::thread::spawn(move || {
        let paths = paths(&app);
        let previous = paths.load();
        let emit = |step: setup::Step| {
            let _ = app.emit("setup-step", step);
        };
        let state = app.state::<AppState>();
        let working = state.working.lock().unwrap();
        // Packages may change under a running server: stop it first.
        stop_services(&state);
        let result = setup::run(&paths, &previous, request.choices, &request.key, &emit);
        drop(working);
        *state.installing.lock().unwrap() = false;
        let _ = app.emit("setup-finished", result.err());
    });
    Ok(())
}

#[tauri::command]
async fn start(app: AppHandle) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || start_services(&app))
        .await
        .map_err(|e| e.to_string())?
}

/// After the setup window changed things: restart and show the app again in the main window.
#[tauri::command]
async fn restart(app: AppHandle) -> Result<(), String> {
    let handle = app.clone();
    let url = tauri::async_runtime::spawn_blocking(move || {
        stop_services(&handle.state::<AppState>());
        start_services(&handle)
    })
    .await
    .map_err(|e| e.to_string())??;
    if let Some(main) = app.get_webview_window("main") {
        let url: tauri::Url = url.parse().map_err(|e| format!("{e}"))?;
        main.navigate(url).map_err(|e| e.to_string())?;
        let _ = main.set_focus();
    }
    Ok(())
}

#[derive(Serialize)]
struct Phone {
    allowed: bool,
    url: Option<String>,
    qr_svg: Option<String>,
}

#[tauri::command]
fn phone(app: AppHandle) -> Phone {
    let choices = paths(&app).load();
    let url = lan_ip().filter(|_| choices.phone).map(|ip| format!("http://{ip}:{}/languages", choices.web_port));
    let qr_svg = url.as_ref().and_then(|u| {
        qrcode::QrCode::new(u.as_bytes()).ok().map(|code| {
            code.render::<qrcode::render::svg::Color>()
                .min_dimensions(220, 220)
                .dark_color(qrcode::render::svg::Color("#111"))
                .light_color(qrcode::render::svg::Color("#fff"))
                .build()
        })
    });
    Phone { allowed: choices.phone, url, qr_svg }
}

fn open_panel(app: &AppHandle, label: &str, title: &str, height: f64) {
    if let Some(window) = app.get_webview_window(label) {
        let _ = window.set_focus();
        return;
    }
    let page = format!("index.html#{label}");
    let _ = WebviewWindowBuilder::new(app, label, WebviewUrl::App(page.into()))
        .title(title)
        .inner_size(620.0, height)
        .resizable(true)
        .build();
}

pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            // Backups and Anki decks are downloads, which a web view drops unless it's asked to
            // keep them: they go to the Downloads folder, and the file manager shows them.
            let config = app.config().app.windows[0].clone();
            WebviewWindowBuilder::from_config(app.handle(), &config)?
                .on_download(|webview, event| {
                    if let DownloadEvent::Finished { success: true, .. } = event {
                        if let Ok(folder) = webview.app_handle().path().download_dir() {
                            let opener = if setup::MAC { "/usr/bin/open" } else { "xdg-open" };
                            let _ = Command::new(opener).arg(folder).spawn();
                        }
                    }
                    true
                })
                .build()?;
            Ok(())
        })
        .plugin(tauri_plugin_opener::init())
        .manage(AppState::default())
        .menu(|app| {
            #[cfg(target_os = "macos")]
            {
                // The standard Mac menus, in the app's language, plus Setup.
                let sep = || PredefinedMenuItem::separator(app);
                let about = AboutMetadata { name: Some("DeepGlottt".into()), ..Default::default() };
                let app_menu = Submenu::with_items(
                    app,
                    "DeepGlottt",
                    true,
                    &[
                        &PredefinedMenuItem::about(app, Some(&t("menu.about")), Some(about))?,
                        &sep()?,
                        &PredefinedMenuItem::services(app, Some(&t("menu.services")))?,
                        &sep()?,
                        &PredefinedMenuItem::hide(app, Some(&t("menu.hide")))?,
                        &PredefinedMenuItem::hide_others(app, Some(&t("menu.hide_others")))?,
                        &PredefinedMenuItem::show_all(app, Some(&t("menu.show_all")))?,
                        &sep()?,
                        &PredefinedMenuItem::quit(app, Some(&t("menu.quit")))?,
                    ],
                )?;
                let file = Submenu::with_items(app, t("menu.file"), true, &[&PredefinedMenuItem::close_window(app, Some(&t("menu.close")))?])?;
                let edit = Submenu::with_items(
                    app,
                    t("menu.edit"),
                    true,
                    &[
                        &PredefinedMenuItem::undo(app, Some(&t("menu.undo")))?,
                        &PredefinedMenuItem::redo(app, Some(&t("menu.redo")))?,
                        &sep()?,
                        &PredefinedMenuItem::cut(app, Some(&t("menu.cut")))?,
                        &PredefinedMenuItem::copy(app, Some(&t("menu.copy")))?,
                        &PredefinedMenuItem::paste(app, Some(&t("menu.paste")))?,
                        &PredefinedMenuItem::select_all(app, Some(&t("menu.select_all")))?,
                    ],
                )?;
                let view = Submenu::with_items(app, t("menu.view"), true, &[&PredefinedMenuItem::fullscreen(app, Some(&t("menu.fullscreen")))?])?;
                let window = Submenu::with_items(
                    app,
                    t("menu.window"),
                    true,
                    &[
                        &PredefinedMenuItem::minimize(app, Some(&t("menu.minimize")))?,
                        &PredefinedMenuItem::maximize(app, Some(&t("menu.zoom")))?,
                        &sep()?,
                        &PredefinedMenuItem::close_window(app, Some(&t("menu.close")))?,
                    ],
                )?;
                let setup = Submenu::with_items(
                    app,
                    t("menu.setup"),
                    true,
                    &[
                        &MenuItem::with_id(app, "setup", t("menu.change"), true, None::<&str>)?,
                        &MenuItem::with_id(app, "phone", t("menu.phone"), true, None::<&str>)?,
                        &MenuItem::with_id(app, "logs", t("menu.logs"), true, None::<&str>)?,
                    ],
                )?;
                Menu::with_items(app, &[&app_menu, &file, &edit, &view, &window, &setup])
            }
            // Linux: one menu in the window, with Quit.
            #[cfg(not(target_os = "macos"))]
            {
                let setup = Submenu::with_items(
                    app,
                    t("menu.setup"),
                    true,
                    &[
                        &MenuItem::with_id(app, "setup", t("menu.change"), true, None::<&str>)?,
                        &MenuItem::with_id(app, "phone", t("menu.phone"), true, None::<&str>)?,
                        &MenuItem::with_id(app, "logs", t("menu.logs"), true, None::<&str>)?,
                        &PredefinedMenuItem::separator(app)?,
                        &PredefinedMenuItem::quit(app, Some(&t("menu.quit")))?,
                    ],
                )?;
                Menu::with_items(app, &[&setup])
            }
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            "setup" => open_panel(app, "setup", &t("window.setup"), 720.0),
            "phone" => open_panel(app, "phone", &t("phone.title"), 560.0),
            "logs" => {
                let opener = if setup::MAC { "/usr/bin/open" } else { "xdg-open" };
                let _ = Command::new(opener).arg(paths(app).logs()).spawn();
            }
            _ => {}
        })
        .invoke_handler(tauri::generate_handler![machine, messages, check_key, install, start, restart, phone])
        .build(tauri::generate_context!())
        .expect("error while building DeepGlottt")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                QUITTING.store(true, Ordering::SeqCst);
                let state = app.state::<AppState>();
                // Give a start or an installation under way a moment to stop what it started.
                let start = Instant::now();
                while state.working.try_lock().is_err() && start.elapsed() < Duration::from_secs(12) {
                    std::thread::sleep(Duration::from_millis(100));
                }
                stop_services(&state);
            }
        });
}
