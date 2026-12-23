// Glotti: the DeepGlottt companion as a floating desktop pet (like Codex Pets), part of
// DeepGlottt.app.
//
// A small transparent panel that sits above other windows on every Space. It reads
// progress from the server (no AI model involved) and shows how Glotti feels: fed when
// you've reviewed today, hungry in the afternoon if you haven't, sad after two days off.
// Click: open DeepGlottt. Drag: move it. Right-click: hide it for a while, turn it off,
// open at login, a quick card, today's word (Desk.swift). Whether it shows at all is the learner's "desktop_pet" setting (asked
// during setup, changeable in Settings), so the web app and the pet agree.

import Cocoa
import ServiceManagement
import SwiftUI

let dailyFood = 20  // same as the web companion
let petSize: CGFloat = 96
let panelSize = NSSize(width: 250, height: 190)
/// Launches the app at login with --pet: the pet only, no window, no model.
let loginAgent = SMAppService.agent(plistName: "com.deepglottt.mac.pet.plist")

// MARK: - Data

struct Overview: Decodable {
    struct Totals: Decodable { let due: Int; let new_available: Int; let reviews_today: Int }
    struct Day: Decodable { let by_lang: [String: Int] }
    struct Activity: Decodable { let days: [Day]; let streak: Int }
    struct Counts: Decodable { let due: Int; let new_available: Int }
    struct Profile: Decodable { let active: Bool }
    struct Language: Decodable { let code: String; let name: String; let counts: Counts; let profile: Profile }
    struct Learner: Decodable { let pet_name: String?; let desktop_pet: Bool? }
    let totals: Totals
    let activity: Activity
    let languages: [Language]
    let learner: Learner?
    /// nil: a server from before the stripes.
    let badges: [Badge]?
}

/// A flag stripe: one per language studied, its border from the best streak in it.
struct Badge: Decodable { let code: String; let rank: String }

enum Mood { case new, thriving, content, hungry, sad, asleep, offline }

func petMood(for o: Overview, hour: Int = Calendar.current.component(.hour, from: Date())) -> Mood {
    let days = o.activity.days
    var since: Int?
    for (i, day) in days.enumerated().reversed() where day.by_lang.values.reduce(0, +) > 0 {
        since = days.count - 1 - i
        break
    }
    guard let since else { return .new }
    let reviews = o.totals.reviews_today
    if reviews >= dailyFood { return hour >= 22 || hour < 6 ? .asleep : .thriving }
    if reviews > 0 { return .content }
    if since >= 2 { return .sad }
    if hour >= 23 || hour < 6 { return .asleep }
    return hour >= 15 ? .hungry : .content
}

final class PetModel: ObservableObject {
    @Published var overview: Overview?
    @Published var mood: Mood = .content
    @Published var hovering = false
    @Published var hopping = false
    /// Today's word (Desk.swift), and whether Glotti is showing it in the bubble right now.
    @Published var word: DeskWord?
    @Published var showingWord = false
    /// Accounts are on and nobody is signed in in the app yet.
    @Published var signedOut = false
    private let wordDayKey = "GlottiWordDay"

    var name: String { overview?.learner?.pet_name ?? "Glotti" }

    /// The speech bubble: always shown when Glotti needs something, otherwise on hover.
    var bubble: String? {
        if showingWord, let w = word {
            return "Word of the day in \(w.language):\n\(w.shown) — \(w.meaning)"
        }
        if signedOut { return "Sign in to DeepGlottt (click me) and I'll know how you're doing." }
        guard let o = overview else { return hovering ? "Can't reach DeepGlottt right now." : nil }
        let left = max(0, dailyFood - o.totals.reviews_today)
        let busiest = o.languages.filter { $0.profile.active }
            .max { ($0.counts.due + $0.counts.new_available) < ($1.counts.due + $1.counts.new_available) }
        let due = busiest.map { "\($0.counts.due + $0.counts.new_available) \($0.name) cards waiting." } ?? ""
        switch mood {
        case .new: return "Hi, I'm \(name)! Every card you review feeds me."
        case .hungry: return "I'm hungry! Keep your \(max(o.activity.streak, 1))-day streak alive. \(due)"
        case .sad: return "I miss you… study today to start a new streak."
        case .thriving: return hovering ? "Full and happy! \(o.activity.streak)-day streak is safe." : nil
        case .content: return hovering ? "\(left) more cards to fill me up. \(due)" : nil
        case .asleep: return hovering ? "Zzz… see you tomorrow." : nil
        case .offline: return nil
        }
    }

    let serverURL: String
    /// Called on the main thread after every refresh (nil: the server wasn't reachable).
    var onRefresh: (Overview?) -> Void = { _ in }

    init(serverURL: String) { self.serverURL = serverURL }

    func refresh() {
        Session.load { self.fetchAll() }
    }

    private func fetchAll() {
        let tz = timeZoneQuery
        guard let url = URL(string: "\(serverURL)/api/languages/overview?tz=\(tz)") else { return }
        Session.send(Session.request(url)) { data, status in
            let decoded = status == 200 ? data.flatMap { try? JSONDecoder().decode(Overview.self, from: $0) } : nil
            self.signedOut = status == 401
            self.overview = decoded
            // The Pi sleeps 03:00–08:00; an unreachable Pi just means Glotti naps.
            self.mood = decoded.map { petMood(for: $0) } ?? (self.signedOut ? .content : .asleep)
            self.onRefresh(decoded)
        }
        fetch(WordOfTheDay.self, "\(serverURL)/api/languages/word-of-the-day?tz=\(tz)") { answer in
            guard let answer, let word = answer.word else { return }
            self.word = word
            // The first time Glotti sees a new day's word, it shows it on its own.
            if UserDefaults.standard.string(forKey: self.wordDayKey) != answer.date {
                UserDefaults.standard.set(answer.date, forKey: self.wordDayKey)
                self.presentWord(speak: false)
            }
        }
    }

    /// Show today's word in the bubble for a while; with `speak`, say it too.
    func presentWord(speak: Bool) {
        guard let word else { return }
        showingWord = true
        hop()
        if speak { Voice.shared.say(word) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 30) { self.showingWord = false }
    }

    func hop() {
        hopping = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { self.hopping = false }
    }
}

// MARK: - Drawing (same shapes as the web companion's 128×128 SVG)

struct PetShape: View {
    let mood: Mood
    let streak: Int
    let badges: [Badge]
    let time: Double

    var body: some View {
        Canvas { ctx, size in
            let k = size.width / 128
            func p(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: x * k, y: y * k) }
            func circle(_ cx: Double, _ cy: Double, _ r: Double) -> Path {
                Path(ellipseIn: CGRect(x: (cx - r) * k, y: (cy - r) * k, width: 2 * r * k, height: 2 * r * k))
            }
            func ellipse(_ cx: Double, _ cy: Double, _ rx: Double, _ ry: Double) -> Path {
                Path(ellipseIn: CGRect(x: (cx - rx) * k, y: (cy - ry) * k, width: 2 * rx * k, height: 2 * ry * k))
            }
            /// "M x y q dx1 dy1 dx y" from the SVG.
            func curve(_ x: Double, _ y: Double, _ cx: Double, _ cy: Double, _ dx: Double, _ dy: Double) -> Path {
                var path = Path()
                path.move(to: p(x, y))
                path.addQuadCurve(to: p(x + dx, y + dy), control: p(x + cx, y + cy))
                return path
            }
            let ink = Color(red: 0.106, green: 0.106, blue: 0.122)
            let line = StrokeStyle(lineWidth: 3.2 * k, lineCap: .round)

            ctx.fill(ellipse(64, 118, 34, 5), with: .color(.black.opacity(0.18)))
            var body = ctx
            body.opacity = mood == .sad ? 0.75 : 0.95
            body.fill(circle(64, 50, 34), with: .color(Color(red: 0.831, green: 0.655, blue: 0.173)))
            body.fill(circle(84, 70, 34), with: .color(Color(red: 0.310, green: 0.498, blue: 0.839).opacity(0.85)))
            body.fill(circle(64, 86, 30), with: .color(Color(red: 0.851, green: 0.325, blue: 0.310).opacity(0.85)))
            body.fill(circle(44, 70, 34), with: .color(Color(red: 0.761, green: 0.278, blue: 0.478).opacity(0.85)))
            ctx.fill(ellipse(64, 72, 34, 30), with: .color(.white.opacity(0.2)))
            let blush = Color(red: 1, green: 0.541, blue: 0.604).opacity(mood == .sad ? 0.2 : 0.55)
            ctx.fill(circle(38, 76, 6), with: .color(blush))
            ctx.fill(circle(90, 76, 6), with: .color(blush))

            // Eyes
            switch mood {
            case .asleep, .offline:
                ctx.stroke(curve(44, 62, 6, 5, 12, 0), with: .color(ink), style: line)
                ctx.stroke(curve(72, 62, 6, 5, 12, 0), with: .color(ink), style: line)
            case .thriving:
                ctx.stroke(curve(43, 64, 7, -9, 14, 0), with: .color(ink), style: line)
                ctx.stroke(curve(71, 64, 7, -9, 14, 0), with: .color(ink), style: line)
            case .sad:
                ctx.fill(ellipse(50, 63, 5, 6), with: .color(ink))
                ctx.fill(ellipse(78, 63, 5, 6), with: .color(ink))
                var brows = Path()
                brows.move(to: p(42, 54)); brows.addLine(to: p(56, 58))
                brows.move(to: p(86, 54)); brows.addLine(to: p(72, 58))
                ctx.stroke(brows, with: .color(ink), style: line)
            default:
                // Blink for 0.15 s every 4 s.
                let blink = time.truncatingRemainder(dividingBy: 4) < 0.15
                let ry = blink ? 0.8 : (mood == .hungry ? 7.5 : 6.5)
                ctx.fill(ellipse(50, 62, 5.5, ry), with: .color(ink))
                ctx.fill(ellipse(78, 62, 5.5, ry), with: .color(ink))
                if !blink {
                    ctx.fill(circle(52, 59, 1.8), with: .color(.white))
                    ctx.fill(circle(80, 59, 1.8), with: .color(.white))
                }
            }

            // Mouth
            switch mood {
            case .sad:
                ctx.stroke(curve(54, 84, 10, -8, 20, 0), with: .color(ink), style: line)
                var tear = Path()
                tear.move(to: p(84, 70))
                tear.addQuadCurve(to: p(84, 80), control: p(87, 76))
                tear.addQuadCurve(to: p(84, 70), control: p(81, 76))
                ctx.fill(tear, with: .color(Color(red: 0.486, green: 0.769, blue: 1)))
            case .hungry:
                ctx.fill(ellipse(64, 82, 6, 7 + 1.5 * sin(time * 6)), with: .color(ink))
            case .asleep, .offline:
                ctx.stroke(curve(58, 80, 6, 3, 12, 0), with: .color(ink), style: line)
            default:
                let smile = curve(52, 78, 12, 12, 24, 0)
                if mood == .thriving { ctx.fill(smile, with: .color(Color(red: 0.89, green: 0.365, blue: 0.416))) }
                ctx.stroke(smile, with: .color(ink), style: StrokeStyle(lineWidth: 3.5 * k, lineCap: .round))
            }

            drawStripes(ctx, k: k)

            // Days in a row over all languages: a cap at 7, a crown at 30.
            if streak >= 30 {
                var crown = Path()
                for (x, y) in [(44.0, 22.0), (52, 34), (64, 18), (76, 34), (84, 22), (82, 40), (46, 40)] {
                    crown.isEmpty ? crown.move(to: p(x, y)) : crown.addLine(to: p(x, y))
                }
                crown.closeSubpath()
                ctx.fill(crown, with: .color(Color(red: 0.961, green: 0.773, blue: 0.259)))
            } else if streak >= 7 {
                var cap = Path()
                cap.move(to: p(40, 31))
                cap.addLine(to: p(52, 12))
                cap.addLine(to: p(90, 20))
                cap.addLine(to: p(88, 33))
                cap.addQuadCurve(to: p(40, 31), control: p(64, 22))
                cap.closeSubpath()
                ctx.fill(cap, with: .color(Color(red: 0.310, green: 0.498, blue: 0.839)))
                ctx.stroke(cap, with: .color(.white), style: StrokeStyle(lineWidth: 1.5 * k, lineJoin: .round))
                ctx.stroke(curve(46, 27, 20, -8, 42, 0), with: .color(Color(red: 0.961, green: 0.773, blue: 0.259)), lineWidth: 2 * k)
            }
            if mood == .asleep {
                let rise = time.truncatingRemainder(dividingBy: 3) / 3
                ctx.opacity = 1 - rise
                ctx.draw(Text("z").font(.system(size: 16 * k, weight: .bold)).foregroundColor(.secondary), at: p(98, 30 - 14 * rise))
            }
        }
    }
}

/// The same flags, borders and places as the web pet (Stripes.tsx): change both.
private let flags: [String: (colors: [UInt32], upright: Bool, disc: UInt32?)] = [
    "de": ([0x1b1b1f, 0xdd1f26, 0xffce00], false, nil),
    "fr": ([0x1f3f95, 0xffffff, 0xe1303d], true, nil),
    "pl": ([0xffffff, 0xdc143c], false, nil),
    "ja": ([0xffffff], false, 0xbc002d),
    "nl": ([0xae1c28, 0xffffff, 0x21468b], false, nil),
]
private let rankBorders: [String: UInt32] = [
    "plain": 0x5b6470, "bronze": 0xb5682c, "silver": 0xc9d1db, "gold": 0xf5c542, "diamond": 0x5fe0f5,
]

private func rgb(_ hex: UInt32) -> Color {
    Color(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255)
}

extension PetShape {
    /// The rack on Glotti's chest: 15 × 10 stripes in centred rows of three.
    func drawStripes(_ ctx: GraphicsContext, k: Double) {
        let known = badges.filter { flags[$0.code] != nil }
        for (i, badge) in known.enumerated() {
            guard let flag = flags[badge.code] else { continue }
            let row = i / 3
            let inRow = Double(min(3, known.count - row * 3))
            let x = 64 - (inRow * 15 + (inRow - 1) * 1.5) / 2 + Double(i % 3) * 16.5
            let y = 91 + Double(row) * 11.5
            func rect(_ dx: Double, _ dy: Double, _ w: Double, _ h: Double) -> CGRect {
                CGRect(x: (x + dx) * k, y: (y + dy) * k, width: w * k, height: h * k)
            }
            let edge = Path(roundedRect: rect(0, 0, 15, 10), cornerRadius: 1.6 * k)
            ctx.fill(edge, with: .color(rgb(rankBorders[badge.rank] ?? 0x5b6470)))
            ctx.stroke(edge, with: .color(rgb(0x1b1b1f)), lineWidth: 0.5 * k)
            let n = Double(flag.colors.count)
            for (j, color) in flag.colors.enumerated() {
                let band = flag.upright
                    ? rect(1.5 + Double(j) * 12 / n, 1.5, 12 / n, 7)
                    : rect(1.5, 1.5 + Double(j) * 7 / n, 12, 7 / n)
                ctx.fill(Path(band), with: .color(rgb(color)))
            }
            if let disc = flag.disc {
                ctx.fill(Path(ellipseIn: rect(5.4, 2.9, 4.2, 4.2)), with: .color(rgb(disc)))
            }
            if badge.rank == "diamond" {
                ctx.stroke(Path(rect(1.5, 1.5, 12, 7)), with: .color(.white), lineWidth: 0.8 * k)
            }
        }
    }
}

struct PetView: View {
    @ObservedObject var model: PetModel

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30)) { timeline in
            let t = timeline.date.timeIntervalSinceReferenceDate
            VStack(spacing: 4) {
                Spacer(minLength: 0)
                if let text = model.bubble {
                    Text(text)
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(.primary)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.horizontal, 10).padding(.vertical, 7)
                        .background(
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .fill(.regularMaterial)
                                .shadow(color: .black.opacity(0.18), radius: 4, y: 1)
                        )
                        .frame(maxWidth: panelSize.width - 20)
                        .transition(.opacity)
                }
                PetShape(mood: model.mood, streak: model.overview?.activity.streak ?? 0,
                         badges: model.overview?.badges ?? [], time: t)
                    .frame(width: petSize, height: petSize)
                    .offset(y: offset(t))
                    .scaleEffect(model.hovering ? 1.06 : 1, anchor: .bottom)
            }
            .frame(width: panelSize.width, height: panelSize.height)
            .animation(.easeOut(duration: 0.2), value: model.hovering)
        }
    }

    private func offset(_ t: Double) -> CGFloat {
        if model.hopping { return -14 }
        switch model.mood {
        case .hungry: return CGFloat(sin(t * 5) * 2.5)        // fidgety
        case .sad, .asleep, .offline: return CGFloat(sin(t * 1.2) * 1.2)  // slow breathing
        default: return CGFloat(sin(t * 2.2) * 3)              // gentle bob
        }
    }
}

// MARK: - Window

/// Handles all mouse input itself: click opens DeepGlottt, drag moves the pet.
final class PetContainer: NSView {
    let model: PetModel
    var onClick: () -> Void = {}
    var onMenu: (NSEvent) -> Void = { _ in }
    private var downAt: NSPoint?

    init(model: PetModel) {
        self.model = model
        super.init(frame: NSRect(origin: .zero, size: panelSize))
        let host = NSHostingView(rootView: PetView(model: model))
        host.frame = bounds
        host.autoresizingMask = [.width, .height]
        addSubview(host)
    }

    required init?(coder: NSCoder) { fatalError() }

    /// Only the pet itself (bottom-centre) catches the mouse; the rest of the panel is click-through.
    var petRect: NSRect {
        NSRect(x: (panelSize.width - petSize) / 2, y: 0, width: petSize, height: petSize)
    }

    override func hitTest(_ point: NSPoint) -> NSView? {
        petRect.contains(convert(point, from: superview)) ? self : nil
    }

    override func mouseDown(with event: NSEvent) { downAt = NSEvent.mouseLocation }
    override func mouseDragged(with event: NSEvent) {
        guard let start = downAt else { return }
        let now = NSEvent.mouseLocation
        if hypot(now.x - start.x, now.y - start.y) > 3 {
            downAt = nil
            window?.performDrag(with: event)
        }
    }
    override func mouseUp(with event: NSEvent) {
        if downAt != nil { onClick() }
        downAt = nil
    }
    override func rightMouseDown(with event: NSEvent) { onMenu(event) }
}

/// Owns the pet's panel: shows it when the learner wants the desktop pet and hasn't
/// hidden it for now, and handles its menu.
final class PetController: NSObject {
    let model: PetModel
    private var panel: NSPanel!
    private var container: PetContainer!
    private var timer: Timer?
    private let hiddenKey = "GlottiHiddenUntil"
    /// The learner's setting from the server; nil until the first answer arrives.
    private(set) var wanted: Bool?
    private var quickCard: QuickCardController!
    var onOpen: () -> Void = {}
    /// The pet is off (turned off from its menu or in Settings); called after every check.
    var onTurnedOff: () -> Void = {}

    init(serverURL: String) {
        model = PetModel(serverURL: serverURL)
        super.init()
        quickCard = QuickCardController(serverURL: serverURL)
        quickCard.model.onReviewed = { [weak self] in self?.refresh() }
        quickCard.model.onOpenApp = { [weak self] in self?.onOpen() }
    }

    var hiddenUntil: Date? {
        get { UserDefaults.standard.object(forKey: hiddenKey) as? Date }
        set { UserDefaults.standard.set(newValue, forKey: hiddenKey) }
    }

    func start() {
        panel = NSPanel(
            contentRect: NSRect(origin: .zero, size: panelSize),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.level = .floating
        panel.collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        panel.isMovable = true
        panel.hidesOnDeactivate = false

        container = PetContainer(model: model)
        container.onClick = { [weak self] in
            self?.model.hop()
            self?.onOpen()
        }
        container.onMenu = { [weak self] event in
            guard let self else { return }
            self.showMenu(event, in: self.container)
        }
        panel.contentView = container

        // Remember where the pet was dragged to (bottom-right corner the first time).
        panel.setFrameAutosaveName("GlottiPet")
        if UserDefaults.standard.string(forKey: "NSWindow Frame GlottiPet") == nil, let screen = NSScreen.main {
            let area = screen.visibleFrame
            panel.setFrameOrigin(NSPoint(x: area.maxX - panelSize.width - 12, y: area.minY + 8))
        }

        // Hover: check where the mouse is (tracking areas misfire on non-activating panels).
        Timer.scheduledTimer(withTimeInterval: 0.15, repeats: true) { [weak self] _ in
            guard let self, self.panel.isVisible else { return }
            let frame = self.panel.frame
            let pet = self.container.petRect.offsetBy(dx: frame.minX, dy: frame.minY)
            let over = pet.contains(NSEvent.mouseLocation)
            if over != self.model.hovering { self.model.hovering = over }
        }

        model.onRefresh = { [weak self] overview in
            guard let self else { return }
            // Unreachable server (the nightly halt): keep the last answer.
            if let overview {
                self.wanted = overview.learner?.desktop_pet ?? false
                UserDefaults.standard.set(self.wanted, forKey: "GlottiWanted")
            } else if self.model.signedOut, UserDefaults.standard.object(forKey: "GlottiWanted") != nil {
                // Signed out (accounts on): keep showing if it showed before, to ask for a sign-in.
                self.wanted = UserDefaults.standard.bool(forKey: "GlottiWanted")
            }
            self.update()
            if self.wanted == false { self.onTurnedOff() }
        }
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 120, repeats: true) { [weak self] _ in self?.refresh() }
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didWakeNotification, object: nil, queue: .main
        ) { [weak self] _ in self?.refresh() }
    }

    func refresh() { model.refresh() }

    /// Show or hide the panel to match the setting and any "hide for now".
    func update() {
        if let until = hiddenUntil, until <= Date() { hiddenUntil = nil }
        let show = wanted == true && hiddenUntil == nil
        if show, !panel.isVisible { panel.orderFrontRegardless() }
        if !show, panel.isVisible { panel.orderOut(nil) }
        if let until = hiddenUntil {
            DispatchQueue.main.asyncAfter(deadline: .now() + max(1, until.timeIntervalSinceNow)) { [weak self] in
                self?.refresh()
            }
        }
    }

    func showMenu(_ event: NSEvent, in view: NSView) {
        let menu = NSMenu()
        menu.addItem(withTitle: "Open DeepGlottt", action: #selector(openFromMenu), keyEquivalent: "").target = self
        let due = model.overview?.totals.due ?? 0
        let quick = NSMenuItem(
            title: due > 0 ? "Quick card (\(due) due)" : "Quick card", action: #selector(openQuickCard), keyEquivalent: "")
        quick.target = self
        menu.addItem(quick)
        if let word = model.word {
            menu.addItem(withTitle: "Say today's word: \(word.shown)", action: #selector(sayWord), keyEquivalent: "").target = self
        }
        menu.addItem(.separator())
        menu.addItem(withTitle: "Hide for an hour", action: #selector(hideForAnHour), keyEquivalent: "").target = self
        menu.addItem(withTitle: "Hide until tomorrow", action: #selector(hideUntilTomorrow), keyEquivalent: "").target = self
        menu.addItem(withTitle: "Turn off \(model.name)", action: #selector(turnOff), keyEquivalent: "").target = self
        menu.addItem(.separator())
        let login = NSMenuItem(title: "Show \(model.name) at login", action: #selector(toggleLogin), keyEquivalent: "")
        login.target = self
        login.state = loginAgent.status == .enabled ? .on : .off
        menu.addItem(login)
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quit DeepGlottt", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
        NSMenu.popUpContextMenu(menu, with: event, for: view)
    }

    @objc func openFromMenu() { onOpen() }

    @objc func openQuickCard() { quickCard.show(near: panel.isVisible ? panel.frame : nil) }

    @objc func sayWord() { model.presentWord(speak: true) }

    func hide(until date: Date) {
        hiddenUntil = date
        update()
    }

    @objc func hideForAnHour() { hide(until: Date().addingTimeInterval(3600)) }

    @objc func hideUntilTomorrow() {
        let calendar = Calendar.current
        let tomorrow = calendar.date(byAdding: .day, value: 1, to: calendar.startOfDay(for: Date()))!
        hide(until: calendar.date(byAdding: .hour, value: 6, to: tomorrow)!)
    }

    /// Off everywhere: the setting changes on the server, so Settings shows it too.
    @objc func turnOff() {
        wanted = false
        update()
        try? loginAgent.unregister()
        Session.send(Session.request(
            URL(string: "\(model.serverURL)/api/languages/pet")!, method: "PUT", json: ["desktop": false]))
        onTurnedOff()
    }

    @objc func toggleLogin() {
        do {
            if loginAgent.status == .enabled {
                try loginAgent.unregister()
            } else {
                try loginAgent.register()
            }
        } catch {
            NSLog("DeepGlottt: open-at-login change failed: \(error)")
        }
    }
}
