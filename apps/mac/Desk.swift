// Glotti on the desk: a quick card from the pet's menu, and a word of the day.
//
// Quick card: a small window with the most overdue card of the language with the most
// cards due. Space shows the answer, 1–4 grade it (Again, Hard, Good, Easy), the next
// one follows. Ratings go to the same review endpoint as the app, so the schedule is
// one and the same. New words aren't offered here: they need the full introduction.
// Word of the day: the server picks it (the same word all day, languages take turns);
// Glotti shows it in a bubble the first time it sees it each day, and says it when
// asked from the menu (the recording from the dictionary, else a voice of this Mac).

import AVFoundation
import Cocoa
import SwiftUI
import WebKit

struct DeskWord: Decodable, Equatable {
    let id: String
    let lang: String
    let language: String
    let word: String
    let article: String?
    let reading: String?
    let romanization: String?
    let ipa: String?
    let audio: String?
    let meaning: String
    let example: String?
    let translation: String?
    let context: String?
    let is_new: Bool
    let previews: [String: Double]?

    var shown: String { [article, word].compactMap { $0 }.joined(separator: " ") }
}

struct WordOfTheDay: Decodable { let date: String; let word: DeskWord? }
struct QuickCardAnswer: Decodable { let card: DeskWord?; let due: Int }

// MARK: - Speaking

/// Says a word: the dictionary's recording of a real speaker when there is one,
/// otherwise this Mac's voice for the language.
final class Voice {
    static let shared = Voice()
    private let synthesizer = AVSpeechSynthesizer()
    private var player: AVPlayer?
    private let locales = ["de": "de-DE", "fr": "fr-FR", "pl": "pl-PL", "ja": "ja-JP", "nl": "nl-NL"]

    func say(_ word: DeskWord) {
        if let audio = word.audio, let url = URL(string: audio) {
            player = AVPlayer(url: url)
            player?.play()
            return
        }
        speak(word.shown, lang: word.lang)
    }

    func speak(_ text: String, lang: String) {
        synthesizer.stopSpeaking(at: .immediate)
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: locales[lang] ?? lang)
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate * 0.9
        synthesizer.speak(utterance)
    }
}

// MARK: - Server

/// With accounts turned on, the server needs to know who is asking. Glotti borrows the
/// login of the app's own window (its cookie in the shared WebKit store): sign in once
/// in DeepGlottt and the pet and the quick card are yours too. Without accounts there
/// is no cookie and nothing to send.
enum Session {
    private(set) static var cookie: String?
    /// The last answer was 401: someone has to sign in in the app first.
    static var signedOut = false

    /// Read the current login (call before a round of requests; done on the main thread).
    static func load(_ done: @escaping () -> Void) {
        DispatchQueue.main.async {
            WKWebsiteDataStore.default().httpCookieStore.getAllCookies { cookies in
                let live = cookies.filter { $0.name == "dt_token" && ($0.expiresDate.map { $0 > Date() } ?? true) }
                // Only the login for this app's own server (the window's address or the pet's).
                let hosts = [appURL.host, URL(string: serverURL)?.host].compactMap { $0 }
                let mine = live.first { cookie in
                    let domain = cookie.domain.trimmingCharacters(in: ["."])
                    return hosts.contains { $0 == domain || $0.hasSuffix("." + domain) }
                }
                cookie = mine.map { "dt_token=\($0.value)" }
                done()
            }
        }
    }

    static func request(_ url: URL, method: String = "GET", json: [String: Any]? = nil) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.timeoutInterval = 10
        request.httpShouldHandleCookies = false
        if let cookie { request.setValue(cookie, forHTTPHeaderField: "Cookie") }
        if let json {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try? JSONSerialization.data(withJSONObject: json)
        }
        return request
    }

    /// Send it; `done` gets the body and the status on the main thread.
    static func send(_ request: URLRequest, done: @escaping (Data?, Int) -> Void = { _, _ in }) {
        URLSession.shared.dataTask(with: request) { data, response, _ in
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            DispatchQueue.main.async {
                if status == 401 { signedOut = true } else if status == 200 { signedOut = false }
                done(data, status)
            }
        }.resume()
    }
}

func fetch<T: Decodable>(_ type: T.Type, _ url: String, done: @escaping (T?) -> Void) {
    guard let url = URL(string: url) else { return done(nil) }
    Session.send(Session.request(url)) { data, status in
        done(status == 200 ? data.flatMap { try? JSONDecoder().decode(T.self, from: $0) } : nil)
    }
}

var timeZoneQuery: String {
    TimeZone.current.identifier.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? ""
}

// MARK: - Quick card

final class QuickCardModel: ObservableObject {
    enum Phase { case loading, front, back, done, offline, signedOut }
    @Published var card: DeskWord?
    @Published var due = 0
    @Published var phase = Phase.loading
    @Published var reviewed = 0
    let serverURL: String
    private var shownAt = Date()
    var onReviewed: () -> Void = {}
    var onOpenApp: () -> Void = {}

    init(serverURL: String) { self.serverURL = serverURL }

    func load() {
        phase = .loading
        Session.load { self.fetchCard() }
    }

    private func fetchCard() {
        fetch(QuickCardAnswer.self, "\(serverURL)/api/languages/quick-card?tz=\(timeZoneQuery)") { answer in
            guard let answer else { self.phase = Session.signedOut ? .signedOut : .offline; return }
            self.card = answer.card
            self.due = answer.due
            self.phase = answer.card == nil ? .done : .front
            self.shownAt = Date()
        }
    }

    func reveal() {
        guard phase == .front, let card else { return }
        phase = .back
        Voice.shared.say(card)
    }

    func grade(_ rating: Int) {
        guard phase == .back, let card else { return }
        phase = .loading
        let ms = min(3_600_000, Int(Date().timeIntervalSince(shownAt) * 1000))
        let request = Session.request(
            URL(string: "\(serverURL)/api/languages/\(card.lang)/review")!, method: "POST",
            json: ["lexeme_id": card.id, "rating": rating, "duration_ms": ms])
        Session.send(request) { _, status in
            if status == 200 {
                self.reviewed += 1
                self.onReviewed()
                self.load()
            } else {
                self.phase = status == 401 ? .signedOut : .offline
            }
        }
    }
}

/// "1m", "10m", "3h", "4d", "2mo": when a rating would bring the card back.
func interval(_ seconds: Double?) -> String {
    guard let s = seconds else { return "" }
    if s < 3600 { return "\(max(1, Int(s / 60)))m" }
    if s < 86400 { return "\(Int(s / 3600))h" }
    if s < 86400 * 60 { return "\(Int(s / 86400))d" }
    return "\(Int(s / (86400 * 30)))mo"
}

struct QuickCardView: View {
    @ObservedObject var model: QuickCardModel
    let close: () -> Void
    private let grades = [(1, "Again"), (2, "Hard"), (3, "Good"), (4, "Easy")]

    var body: some View {
        VStack(spacing: 10) {
            switch model.phase {
            case .loading:
                Spacer()
                ProgressView()
                Spacer()
            case .offline:
                Spacer()
                Text("Can't reach DeepGlottt right now.").foregroundColor(.secondary)
                Button("Try again") { model.load() }
                Spacer()
            case .signedOut:
                Spacer()
                Text("Sign in to DeepGlottt first.").font(.system(size: 15, weight: .semibold))
                Text("Open the app, sign in, then try again.").foregroundColor(.secondary).font(.system(size: 12))
                HStack {
                    Button("Open DeepGlottt") { model.onOpenApp() }
                    Button("Try again") { model.load() }
                }
                Spacer()
            case .done:
                Spacer()
                Text(model.reviewed > 0 ? "All caught up! \(model.reviewed) reviewed." : "Nothing due right now.")
                    .font(.system(size: 15, weight: .semibold))
                Text("New words are waiting in the app.").foregroundColor(.secondary).font(.system(size: 12))
                Button("Close", action: close).keyboardShortcut(.defaultAction)
                Spacer()
            case .front, .back:
                if let card = model.card { cardBody(card) }
            }
        }
        .padding(16)
        .frame(width: 340, height: 280)
    }

    @ViewBuilder
    private func cardBody(_ card: DeskWord) -> some View {
        HStack {
            Text(card.language).font(.system(size: 11, weight: .medium)).foregroundColor(.secondary)
            Spacer()
            Text("\(model.due) due").font(.system(size: 11)).foregroundColor(.secondary)
        }
        Spacer(minLength: 0)
        HStack(spacing: 6) {
            Text(card.shown).font(.system(size: 26, weight: .semibold)).lineLimit(1).minimumScaleFactor(0.5)
            Button { Voice.shared.say(card) } label: { Image(systemName: "speaker.wave.2") }
                .buttonStyle(.borderless)
                .help("Listen")
        }
        if model.phase == .back {
            if let extra = [card.reading, card.romanization, card.ipa].compactMap({ $0 }).first {
                Text(extra).font(.system(size: 13)).foregroundColor(.secondary)
            }
            Text(card.meaning).font(.system(size: 14)).multilineTextAlignment(.center)
            if let sentence = card.context ?? card.example {
                Text(sentence).font(.system(size: 12)).italic().multilineTextAlignment(.center)
                    .foregroundColor(.secondary).lineLimit(3)
                if card.context == nil, let translation = card.translation {
                    Text(translation).font(.system(size: 11)).foregroundColor(.secondary).lineLimit(2)
                }
            }
        }
        Spacer(minLength: 0)
        if model.phase == .front {
            Button("Show answer") { model.reveal() }
                .keyboardShortcut(.space, modifiers: [])
                .controlSize(.large)
        } else {
            HStack(spacing: 6) {
                ForEach(grades, id: \.0) { rating, label in
                    Button { model.grade(rating) } label: {
                        VStack(spacing: 1) {
                            Text(label).font(.system(size: 12, weight: .medium))
                            Text(interval(card.previews?[String(rating)])).font(.system(size: 10))
                                .foregroundColor(.secondary)
                        }
                        .frame(maxWidth: .infinity)
                    }
                    .keyboardShortcut(KeyEquivalent(Character(String(rating))), modifiers: [])
                    .help("Key \(rating)")
                }
            }
        }
    }
}

/// The quick-card window, next to the pet.
final class QuickCardController: NSObject, NSWindowDelegate {
    let model: QuickCardModel
    private var window: NSPanel?
    private var keys: Any?

    init(serverURL: String) {
        model = QuickCardModel(serverURL: serverURL)
        super.init()
    }

    /// Space shows the answer, 1–4 grade, Esc closes: handled here, since plain-key
    /// shortcuts on SwiftUI buttons aren't reliable in a non-activating panel.
    private func handle(_ event: NSEvent) -> NSEvent? {
        guard let window, event.window === window, event.modifierFlags.intersection([.command, .control, .option]).isEmpty
        else { return event }
        switch event.charactersIgnoringModifiers {
        case " ":
            if model.phase == .front { model.reveal() } else if model.phase == .done { window.close() }
        case "1", "2", "3", "4":
            model.grade(Int(event.charactersIgnoringModifiers!)!)
        case "\u{1b}":
            window.close()
        default:
            return event
        }
        return nil
    }


    func show(near anchor: NSRect?) {
        if window == nil {
            let panel = NSPanel(
                contentRect: NSRect(x: 0, y: 0, width: 340, height: 280),
                // Non-activating: it takes the keyboard (space, 1–4) without having to
                // bring the whole app forward, which macOS won't do for an accessory app.
                styleMask: [.titled, .closable, .utilityWindow, .nonactivatingPanel],
                backing: .buffered, defer: false)
            panel.title = "Quick card"
            panel.level = .floating
            panel.isReleasedWhenClosed = false
            panel.becomesKeyOnlyIfNeeded = false
            panel.delegate = self
            panel.contentView = NSHostingView(rootView: QuickCardView(model: model) { [weak panel] in panel?.close() })
            window = panel
        }
        guard let window else { return }
        if let anchor {
            // Above the pet, kept on screen.
            let area = NSScreen.main?.visibleFrame ?? anchor
            var origin = NSPoint(x: anchor.midX - window.frame.width / 2, y: anchor.maxY + 6)
            origin.x = min(max(origin.x, area.minX + 8), area.maxX - window.frame.width - 8)
            origin.y = min(max(origin.y, area.minY + 8), area.maxY - window.frame.height - 8)
            window.setFrameOrigin(origin)
        } else {
            window.center()
        }
        model.reviewed = 0
        model.load()
        if keys == nil {
            keys = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
                self?.handle(event) ?? event
            }
        }
        window.makeKeyAndOrderFront(nil)
    }
}
