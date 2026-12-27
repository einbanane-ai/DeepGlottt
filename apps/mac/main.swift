// DeepGlottt for Mac: opens the DeepGlottt UI (served by the Pi) and runs the heavy
// model (Ollama, Gemma 4 12B) on this Mac only while it's in use. Glotti, the desktop
// pet (Pet.swift), lives in the same app.
//
// - Opened normally (Dock, Finder, Spotlight): a window with the app, model on.
//   Closing the window stops the model; the app then stays only as the pet when the
//   pet is on, and quits otherwise.
// - Opened by a deepglottt:// link (the "Use this Mac" button in the web UI): no
//   window, just a menu-bar icon; the model stops once it has sat unused for
//   IDLE_MINUTES (and the app quits, unless the pet is showing).
// - Opened at login (only if chosen from the pet's menu, with --pet): the pet only.
// Build: apps/mac/build.sh

import Cocoa
import WebKit

/// A network address written into Info.plist by build.sh from apps/mac/local.env.
func setting(_ key: String) -> String {
    guard let value = Bundle.main.object(forInfoDictionaryKey: key) as? String, !value.isEmpty else {
        fatalError("\(key) is not set: fill in apps/mac/local.env and run apps/mac/build.sh")
    }
    return value
}

let ollamaPath = "/opt/homebrew/opt/ollama/bin/ollama"
// Tailscale address only: the server can reach the model, the rest of the network can't.
let macAddress = setting("DGMacAddress")
let ollamaHost = "\(macAddress):11434"
// The https address (tailscale serve on the server), so speaking practice can use the microphone.
let appURL = URL(string: setting("DGAppURL"))!
let idleMinutes = 15
// The plain-http server address the pet reads progress from.
let serverURL = setting("DGServerURL")
let launchedForPet = CommandLine.arguments.contains("--pet")

final class ModelServer {
    private var process: Process?
    private(set) var status = "Starting…"
    // Set when the app begins quitting, so a start still running on a background
    // thread can't leave an orphaned `ollama serve` behind.
    private let lock = NSLock()
    private var shuttingDown = false

    var ownsProcess: Bool { process?.isRunning == true }

    func isUp() -> Bool { request("/api/version") != nil }

    func start() {
        lock.lock()
        let stopping = shuttingDown
        lock.unlock()
        if stopping { return }
        if ownsProcess || isUp() {
            status = "Model on (Gemma 4 12B)"
            return
        }
        guard FileManager.default.isExecutableFile(atPath: ollamaPath) else {
            status = "Ollama not installed (brew install ollama)"
            return
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: ollamaPath)
        process.arguments = ["serve"]
        var env = ProcessInfo.processInfo.environment
        env["OLLAMA_HOST"] = ollamaHost
        env["OLLAMA_KEEP_ALIVE"] = "10m"  // free the RAM 10 min after the last request
        env["OLLAMA_MAX_LOADED_MODELS"] = "1"
        env["OLLAMA_CONTEXT_LENGTH"] = "16384"
        env["OLLAMA_FLASH_ATTENTION"] = "1"
        env["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
        process.environment = env
        let logURL = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/deepglottt-ollama.log")
        FileManager.default.createFile(atPath: logURL.path, contents: nil)
        if let log = try? FileHandle(forWritingTo: logURL) {
            log.seekToEndOfFile()
            process.standardOutput = log
            process.standardError = log
        }
        do {
            lock.lock()
            if shuttingDown {
                lock.unlock()
                return
            }
            try process.run()
            self.process = process
            lock.unlock()
            // Binding fails if Tailscale is down; give it a moment to tell.
            for _ in 0..<20 where !isUp() { Thread.sleep(forTimeInterval: 0.25) }
            status = isUp() ? "Model on (Gemma 4 12B)" : "Model didn't start: is Tailscale on?"
        } catch {
            lock.unlock()
            status = "Couldn't start the model: \(error.localizedDescription)"
        }
    }

    /// Stop the model. `quitting` also refuses any start still in flight, so the app
    /// can't leave an orphaned `ollama serve` behind; a window closing isn't quitting.
    func stop(quitting: Bool = true) {
        lock.lock()
        shuttingDown = quitting
        let process = self.process
        lock.unlock()
        guard let process, process.isRunning else { return }
        process.terminate()
        for _ in 0..<20 where process.isRunning { Thread.sleep(forTimeInterval: 0.25) }
        if process.isRunning { kill(process.processIdentifier, SIGKILL) }
        self.process = nil
        status = "Model off"
    }

    /// Number of models loaded in memory right now (nil if the server is unreachable).
    func loadedModels() -> Int? {
        guard let data = request("/api/ps"),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let models = json["models"] as? [Any] else { return nil }
        return models.count
    }

    private func request(_ path: String) -> Data? {
        var result: Data?
        let done = DispatchSemaphore(value: 0)
        var request = URLRequest(url: URL(string: "http://\(ollamaHost)\(path)")!)
        request.timeoutInterval = 1.5
        URLSession.shared.dataTask(with: request) { data, response, _ in
            if (response as? HTTPURLResponse)?.statusCode == 200 { result = data }
            done.signal()
        }.resume()
        _ = done.wait(timeout: .now() + 2)
        return result
    }
}

/// Lets the Pi ask Claude (this Mac's Claude Code login) for accuracy-critical answers.
/// Runs apps/mac/claude_bridge.py from the app bundle with macOS's own Python.
final class ClaudeBridge {
    private var process: Process?

    func start() {
        guard process?.isRunning != true,
              let script = Bundle.main.path(forResource: "claude_bridge", ofType: "py"),
              FileManager.default.isExecutableFile(atPath: "/opt/homebrew/bin/claude") else { return }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [script]
        var env = ProcessInfo.processInfo.environment
        env["DEEPGLOTTT_BRIDGE_HOST"] = macAddress
        env["DEEPGLOTTT_BRIDGE_CLIENTS"] = setting("DGBridgeClients")
        process.environment = env
        let logURL = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Logs/deepglottt-claude-bridge.log")
        FileManager.default.createFile(atPath: logURL.path, contents: nil)
        if let log = try? FileHandle(forWritingTo: logURL) {
            log.seekToEndOfFile()
            process.standardOutput = log
            process.standardError = log
        }
        try? process.run()
        self.process = process
    }

    func stop() {
        guard let process, process.isRunning else { return }
        process.terminate()
        self.process = nil
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate,
    WKDownloadDelegate
{
    /// Where each running download is being saved.
    var downloads: [ObjectIdentifier: URL] = [:]
    let server = ModelServer()
    let bridge = ClaudeBridge()
    let pet = PetController(serverURL: serverURL)
    var window: NSWindow?
    var statusItem: NSStatusItem?
    var statusLine: NSMenuItem?
    var openedByLink = false
    var idleCount = 0

    func application(_ application: NSApplication, open urls: [URL]) {
        // deepglottt://start from the web UI: model on, no window needed.
        if window == nil { openedByLink = true }
        startModel()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        setUpMenuBar()
        pet.onOpen = { [weak self] in
            self?.openWindow()
            self?.startModel()
        }
        // The pet is off: an app that is only the pet has nothing left to do.
        pet.onTurnedOff = { [weak self] in
            guard let self, self.window == nil, !self.server.ownsProcess else { return }
            NSApp.terminate(nil)
        }
        pet.start()
        if launchedForPet {
            NSApp.setActivationPolicy(.accessory)
        } else {
            startModel()
            if openedByLink {
                NSApp.setActivationPolicy(.accessory)
            } else {
                openWindow()
            }
        }
        Timer.scheduledTimer(withTimeInterval: 60, repeats: true) { [weak self] _ in self?.checkIdle() }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { openWindow() }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        bridge.stop()
        server.stop()
    }

    // Closing the window ends the session: model off. The pet stays if it's on.
    func windowWillClose(_ notification: Notification) {
        window = nil
        guard pet.wanted == true else {
            NSApp.terminate(nil)
            return
        }
        NSApp.setActivationPolicy(.accessory)
        DispatchQueue.global().async { [weak self] in
            self?.bridge.stop()
            self?.server.stop(quitting: false)
            DispatchQueue.main.async { self?.refreshStatus() }
        }
        pet.refresh()  // back from studying: Glotti updates right away
    }

    func startModel() {
        bridge.start()
        DispatchQueue.global().async { [weak self] in
            self?.server.start()
            DispatchQueue.main.async { self?.refreshStatus() }
        }
    }

    func checkIdle() {
        refreshStatus()
        guard window == nil else {
            bridge.start()  // brings the Claude bridge back if it ever stopped (no-op while running)
            idleCount = 0
            return
        }
        guard server.ownsProcess else { return }  // pet only: nothing running to idle out
        bridge.start()
        if (server.loadedModels() ?? 0) == 0 { idleCount += 1 } else { idleCount = 0 }
        guard idleCount >= idleMinutes else { return }
        idleCount = 0
        if pet.wanted == true {
            bridge.stop()
            server.stop(quitting: false)
            refreshStatus()
        } else {
            NSApp.terminate(nil)
        }
    }

    func openWindow() {
        NSApp.setActivationPolicy(.regular)
        if let window {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            return
        }
        let config = WKWebViewConfiguration()
        config.applicationNameForUserAgent = "DeepGlottt-Mac/1"  // the web UI hides its "Use this Mac" button
        let webView = WKWebView(frame: .zero, configuration: config)
        webView.uiDelegate = self
        webView.navigationDelegate = self
        webView.load(URLRequest(url: appURL))
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1280, height: 860),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered, defer: false)
        window.title = "DeepGlottt"
        window.contentView = webView
        window.setFrameAutosaveName("DeepGlotttMain")
        window.delegate = self
        window.center()
        window.makeKeyAndOrderFront(nil)
        self.window = window
        openedByLink = false
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Speaking practice asks for the microphone; the page is our own app, so allow it
    /// (macOS still asks the user once, using NSMicrophoneUsageDescription).
    func webView(
        _ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
        initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
        decisionHandler: @escaping (WKPermissionDecision) -> Void
    ) {
        decisionHandler(origin.host == appURL.host && type == .microphone ? .grant : .deny)
    }

    // A web view shows no dialogs, file pickers or new windows of its own: without these,
    // "Delete", "Add a textbook" and links to other sites would quietly do nothing.

    func webView(
        _ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = message
        alert.runModal()
        completionHandler()
    }

    func webView(
        _ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void
    ) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        completionHandler(alert.runModal() == .alertFirstButtonReturn)
    }

    func webView(
        _ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        completionHandler(panel.runModal() == .OK ? panel.urls : nil)
    }

    /// Links that ask for a new window open in the browser.
    func webView(
        _ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url, ["http", "https"].contains(url.scheme) {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    // Backups and Anki decks are downloads: save them to the Downloads folder and show them there.

    func webView(
        _ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        decisionHandler(navigationAction.shouldPerformDownload ? .download : .allow)
    }

    func webView(
        _ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
    ) {
        decisionHandler(navigationResponse.canShowMIMEType ? .allow : .download)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(
        _ download: WKDownload, decideDestinationUsing response: URLResponse,
        suggestedFilename: String, completionHandler: @escaping (URL?) -> Void
    ) {
        let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
        let name = suggestedFilename as NSString
        var url = folder.appendingPathComponent(suggestedFilename)
        var copy = 2
        while FileManager.default.fileExists(atPath: url.path) {
            url = folder.appendingPathComponent("\(name.deletingPathExtension) \(copy).\(name.pathExtension)")
            copy += 1
        }
        downloads[ObjectIdentifier(download)] = url
        completionHandler(url)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let url = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        downloads.removeValue(forKey: ObjectIdentifier(download))
        let alert = NSAlert()
        alert.messageText = "The download didn't finish."
        alert.informativeText = error.localizedDescription
        alert.runModal()
    }

    func setUpMenuBar() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.image = NSImage(systemSymbolName: "brain", accessibilityDescription: "DeepGlottt")
        let menu = NSMenu()
        let line = NSMenuItem(title: server.status, action: nil, keyEquivalent: "")
        line.isEnabled = false
        menu.addItem(line)
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Open DeepGlottt", action: #selector(openFromMenu), keyEquivalent: "o"))
        menu.addItem(NSMenuItem(title: "Quit and turn the model off", action: #selector(quit), keyEquivalent: "q"))
        item.menu = menu
        statusItem = item
        statusLine = line
        setUpMainMenu()
    }

    // Standard app menu so Cmd-Q, copy/paste and reload work in the window.
    func setUpMainMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(NSMenuItem(title: "Quit DeepGlottt", action: #selector(quit), keyEquivalent: "q"))
        appItem.submenu = appMenu
        main.addItem(appItem)
        let editItem = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(NSMenuItem(title: "Undo", action: Selector(("undo:")), keyEquivalent: "z"))
        edit.addItem(NSMenuItem(title: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x"))
        edit.addItem(NSMenuItem(title: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c"))
        edit.addItem(NSMenuItem(title: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v"))
        edit.addItem(NSMenuItem(title: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a"))
        editItem.submenu = edit
        main.addItem(editItem)
        let viewItem = NSMenuItem()
        let view = NSMenu(title: "View")
        view.addItem(NSMenuItem(title: "Reload", action: #selector(reload), keyEquivalent: "r"))
        viewItem.submenu = view
        main.addItem(viewItem)
        NSApp.mainMenu = main
    }

    func refreshStatus() {
        statusLine?.title = server.status
        statusItem?.button?.appearsDisabled = !server.status.hasPrefix("Model on")
    }

    @objc func openFromMenu() { openWindow() }
    @objc func quit() { NSApp.terminate(nil) }
    @objc func reload() { (window?.contentView as? WKWebView)?.reload() }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()
