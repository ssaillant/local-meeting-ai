import AppKit
import ServiceManagement
import SwiftUI

/// Connects this interface to the recorder it is embedded in (HushScribe).
/// The host fills in the actions and keeps the published state up to date.
@MainActor
public final class RecorderBridge: ObservableObject {
    @Published public var isRecording = false
    @Published public var isPaused = false
    @Published public var status = "Ready"
    @Published public var error: String?
    /// Something the recorder did by itself that the user should know about.
    @Published public var notice: String?
    public var startCall: () -> Void = {}
    public var stop: () -> Void = {}
    public var pause: () -> Void = {}
    public var resume: () -> Void = {}
    public var openSettings: () -> Void = {}
    public init() {}
}

/// Entry points used by the host app.
public enum MeetingNotesUI {
    @MainActor private static var window: NSWindow?
    @MainActor private static let state = AppState()

    /// Show the Meeting Notes window (creating it the first time).
    @MainActor public static func show(bridge: RecorderBridge) {
        state.attach(bridge)
        state.start()
        if window == nil {
            let root = ShellView(bridge: bridge).environmentObject(state)
            let w = NSWindow(contentViewController: NSHostingController(rootView: root))
            w.title = "HushScribe 2.0"
            w.styleMask = [.titled, .closable, .resizable, .miniaturizable, .fullSizeContentView]
            w.titlebarAppearsTransparent = true
            w.titleVisibility = .hidden
            w.setContentSize(NSSize(width: 1180, height: 760))
            w.minSize = NSSize(width: 980, height: 620)
            w.isReleasedWhenClosed = false
            w.setFrameAutosaveName("MeetingNotesMain")
            w.center()
            window = w
        }
        NSApp.setActivationPolicy(.regular)
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    public static func snapshot(outDir: String) { Snapshot.run(outDir: outDir) }

    /// Open the window on its Notes settings panel (called from the host's Settings window).
    @MainActor public static func showNotesSettings(bridge: RecorderBridge) {
        show(bridge: bridge)
        state.showNotesSettings = true
    }

    /// "Start at login" for the host app. Returns an error message, or nil.
    @discardableResult public static func setStartAtLogin(_ on: Bool) -> String? {
        do {
            if on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
            return nil
        } catch { return error.localizedDescription }
    }

    public static var startsAtLogin: Bool { SMAppService.mainApp.status == .enabled }

    /// Recorder options stored in the host app's preferences and read by the recorder.
    public static let englishOnlyKey = "lmaEnglishOnlySpeechModel"
    public static let echoCancelKey = "lmaCancelSpeakerEcho"
    public static var englishOnly: Bool { UserDefaults.standard.bool(forKey: englishOnlyKey) }
    public static var echoCancel: Bool { UserDefaults.standard.bool(forKey: echoCancelKey) }
    public static let removeEmptyKey = "lmaRemoveEmptyCaptures"
    /// On unless switched off: captures in which nothing was said go to the Trash by themselves.
    public static var removeEmptyCaptures: Bool { UserDefaults.standard.object(forKey: removeEmptyKey) as? Bool ?? true }
    public static let separateVoicesKey = "lmaSeparateRemoteVoices"
    public static let autoStopKey = "lmaStopAfterSilence"
    /// On unless switched off.
    public static var autoStopOnSilence: Bool { UserDefaults.standard.object(forKey: autoStopKey) as? Bool ?? true }
}

// MARK: - Window layout: sidebar on the left, page on the right

struct ShellView: View {
    @ObservedObject var bridge: RecorderBridge
    @EnvironmentObject var state: AppState

    var body: some View {
        HStack(spacing: 0) {
            Sidebar(bridge: bridge)
            Group {
                switch state.page {
                case .home: HomePage(bridge: bridge)
                case .meetings: MeetingsPage()
                case .subjects: SubjectsPage()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(RoundedRectangle(cornerRadius: 14).fill(Color(nsColor: .textBackgroundColor)))
            .clipShape(RoundedRectangle(cornerRadius: 14))
            .padding([.trailing, .bottom], 8).padding(.top, 34)
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .ignoresSafeArea()
        .sheet(isPresented: $state.showGlossary) { GlossaryEditor().environmentObject(state) }
        .sheet(isPresented: $state.showNotesSettings) { NotesSettings().environmentObject(state) }
    }
}

struct Sidebar: View {
    @ObservedObject var bridge: RecorderBridge
    @EnvironmentObject var state: AppState
    @State private var startAtLogin = false
    @AppStorage(MeetingNotesUI.echoCancelKey) private var echoCancel = false
    @AppStorage(MeetingNotesUI.autoStopKey) private var autoStop = true
    @AppStorage(MeetingNotesUI.separateVoicesKey) private var separateVoices = true
    @AppStorage(MeetingNotesUI.removeEmptyKey) private var removeEmpty = true

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 8) {
                Image(systemName: "text.bubble.fill").font(.title2)
                Text("HushScribe 2.0").font(.title3.weight(.semibold))
            }
            .padding(.horizontal, 10).padding(.bottom, 14)

            ForEach(Page.allCases) { page in
                navButton(page.rawValue, icon: page.icon, selected: state.page == page) { state.page = page }
            }
            navButton("Glossary", icon: "character.book.closed", selected: false) { state.showGlossary = true }
            navButton("Notes settings", icon: "slider.horizontal.3", selected: false) { state.showNotesSettings = true }
            Spacer()
            Group {
                Toggle("Cancel speaker echo", isOn: $echoCancel)
                    .help("Filter the Mac’s own speaker sound out of the microphone, so a call or video played aloud is not transcribed as you. Applies from the next capture. Try it on a test capture first.")
                Toggle("Tell remote voices apart", isOn: $separateVoices)
                    .help("When a capture ends, the people on the other side are told apart by voice and labelled Speaker 2, Speaker 3 and so on; you can then give them names. For this the other side’s sound is held in memory during the call and discarded when it ends. It is never saved to disk. Applies from the next capture.")
                Toggle("Stop after a minute of silence", isOn: $autoStop)
                    .help("If nobody is heard on either side for one minute, the capture stops by itself, as if you had pressed Stop. Pausing does not count as silence.")
                Toggle("Remove empty captures", isOn: $removeEmpty)
                    .help("A capture in which nothing was transcribed is moved to the Trash by itself a couple of minutes after it ends. It can be put back from the Trash.")
                Toggle("Start at login", isOn: Binding(get: { startAtLogin }, set: { on in
                    MeetingNotesUI.setStartAtLogin(on)
                    startAtLogin = MeetingNotesUI.startsAtLogin
                }))
            }
            .toggleStyle(.checkbox).font(.callout).padding(.horizontal, 10).padding(.bottom, 4)
            navButton("Settings", icon: "gearshape", selected: false, action: bridge.openSettings)
        }
        .padding(.horizontal, 10).padding(.top, 48).padding(.bottom, 14)
        .frame(width: 210)
        .onAppear { startAtLogin = MeetingNotesUI.startsAtLogin }
    }

    func navButton(_ title: String, icon: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: icon).frame(width: 20)
                Text(title)
                Spacer()
            }
            .font(.body.weight(selected ? .semibold : .regular))
            .padding(.horizontal, 10).padding(.vertical, 8)
            .background(RoundedRectangle(cornerRadius: 8).fill(selected ? Color.primary.opacity(0.08) : .clear))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Home

struct HomePage: View {
    @ObservedObject var bridge: RecorderBridge
    @EnvironmentObject var state: AppState
    @State private var editing = EditRequest()

    var body: some View {
        ScrollView {
            HStack(alignment: .top, spacing: 22) {
                VStack(alignment: .leading, spacing: 18) {
                    Text("Home").font(.largeTitle.weight(.semibold))
                    RecorderBanner(bridge: bridge)
                    SpeechModelRow(bridge: bridge)
                    NotesStatus(state: state)
                    MeetingsCard(meetings: state.meetings, running: state.job?.path, open: state.open, edit: $editing)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                OnThisMacCard(info: state.info, count: state.meetings.filter { $0.hasNotes }.count)
                    .frame(width: 250).padding(.top, 58)
            }
            .padding(28)
        }
        .editDialogs($editing)
    }
}

/// The dark banner at the top of Home: start, pause and stop a recording.
/// The choice of speech model, shown under the banner where it cannot be missed.
struct SpeechModelRow: View {
    @ObservedObject var bridge: RecorderBridge
    @AppStorage(MeetingNotesUI.englishOnlyKey) private var englishOnly = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 12) {
                Text("Speech model").font(.callout.weight(.semibold))
                HStack(spacing: 2) {
                    choice("English", "Parakeet v2", on: englishOnly) { englishOnly = true }
                    choice("Multilingual", "Parakeet v3", on: !englishOnly) { englishOnly = false }
                }
                .padding(3).background(RoundedRectangle(cornerRadius: 9).fill(Color.primary.opacity(0.06)))
                .disabled(bridge.isRecording).opacity(bridge.isRecording ? 0.55 : 1)
                Spacer()
            }
            Text(bridge.isRecording
                 ? "This capture is using \(englishOnly ? "English (Parakeet v2)" : "Multilingual (Parakeet v3)"). The choice can be changed once it has stopped."
                 : (englishOnly ? "Best for English, and never writes another language. Used for the next capture."
                                : "Follows whatever language is spoken, including Spanish. Used for the next capture."))
                .font(.caption).foregroundStyle(.secondary)
        }
        .padding(.horizontal, 4)
    }

    func choice(_ title: String, _ sub: String, on: Bool, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                if on { Image(systemName: "checkmark").font(.caption.weight(.bold)) }
                Text(title).font(.callout.weight(on ? .semibold : .regular))
                Text(sub).font(.caption).foregroundStyle(.secondary)
            }
            .padding(.horizontal, 12).padding(.vertical, 5)
            .background(RoundedRectangle(cornerRadius: 7).fill(on ? Color(nsColor: .textBackgroundColor) : .clear))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

struct RecorderBanner: View {
    @ObservedObject var bridge: RecorderBridge

    var body: some View {
        HStack(alignment: .center, spacing: 16) {
            VStack(alignment: .leading, spacing: 6) {
                if bridge.isRecording {
                    HStack(spacing: 8) {
                        Circle().fill(bridge.isPaused ? Color.orange : Color.red).frame(width: 10, height: 10)
                        Text(bridge.isPaused ? "Capture paused" : "Capturing your call").font(.title2.weight(.semibold))
                    }
                    Text("Both sides are being transcribed on this Mac. Stop when the call ends"
                         + (MeetingNotesUI.autoStopOnSilence ? "; it also stops by itself after a minute of silence." : "."))
                } else {
                    Text("Start Call Capture before your call").font(.title2.weight(.semibold))
                    Text("Both sides are transcribed on this Mac. No audio is saved.")
                }
                if bridge.status != "Ready" { Label(bridge.status, systemImage: "hourglass").font(.callout) }
                if let e = bridge.error { Label(e, systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange) }
                if let n = bridge.notice, !bridge.isRecording { Label(n, systemImage: "moon.zzz").font(.callout) }
            }
            .foregroundStyle(.white)
            Spacer()
            if bridge.isRecording {
                Button(bridge.isPaused ? "Resume" : "Pause", action: bridge.isPaused ? bridge.resume : bridge.pause)
                    .buttonStyle(BannerButton(filled: false))
                Button("Stop", action: bridge.stop).buttonStyle(BannerButton(filled: true))
            } else {
                Button("Start Call Capture", action: bridge.startCall).buttonStyle(BannerButton(filled: true))
            }
        }
        .padding(22)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(Color(white: 0.09)))
    }
}

struct BannerButton: ButtonStyle {
    let filled: Bool
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.body.weight(.medium))
            .padding(.horizontal, 14).padding(.vertical, 8)
            .foregroundStyle(filled ? Color.black : Color.white)
            .background(RoundedRectangle(cornerRadius: 9).fill(filled ? Color.white : Color.white.opacity(0.16)))
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

/// "A transcript is ready for notes" / progress while notes are written.
struct NotesStatus: View {
    @ObservedObject var state: AppState

    var body: some View {
        if state.engineMissing {
            Card { Label("The notes engine (lma) was not found at \(Engine.lmaPath).", systemImage: "wrench.and.screwdriver").foregroundStyle(.orange) }
        } else if let job = state.job {
            Card {
                HStack(spacing: 12) {
                    ProgressView().controlSize(.small)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Generating notes with \(job.model)…").font(.callout.weight(.semibold))
                        Text(job.step).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                    }
                    Spacer()
                    Button("Stop", action: state.cancelJob)
                }
            }
        } else if let next = state.pending.first {
            Card {
                HStack(spacing: 12) {
                    Image(systemName: "sparkles").font(.title3).foregroundStyle(.blue)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(state.pending.count == 1 ? "A transcript is ready for notes" : "\(state.pending.count) transcripts are ready for notes")
                            .font(.callout.weight(.semibold))
                        Text(next.subtitle).font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button("Generate notes") { state.makeNotes(next); state.open(next) }.buttonStyle(.borderedProminent)
                }
            }
        }
        if let err = state.lastError {
            Label(err, systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Today / Past list of meetings, time on the left.
struct MeetingsCard: View {
    let meetings: [Meeting]
    var running: String?
    var open: (Meeting) -> Void
    var edit: Binding<EditRequest>?
    @State private var showArchived = false

    var live: [Meeting] { meetings.filter { !$0.isArchived } }
    var archived: [Meeting] { meetings.filter { $0.isArchived } }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if live.isEmpty {
                Text(archived.isEmpty ? "No meetings captured yet." : "Nothing here: every meeting is archived.")
                    .foregroundStyle(.secondary).padding(18)
            }
            // Grouped by how long ago, the way Finder and Notes do it.
            ForEach(DateGroup.allCases) { group in
                let rows = live.filter { $0.group == group }
                if !rows.isEmpty {
                    header(group.title, count: rows.count)
                    ForEach(rows) { m in row(m) }
                }
            }
            if !archived.isEmpty {
                Divider()
                Button { showArchived.toggle() } label: {
                    HStack(spacing: 6) {
                        Image(systemName: showArchived ? "chevron.down" : "chevron.right").font(.caption.weight(.semibold))
                        Image(systemName: "archivebox")
                        Text("Archived").font(.callout.weight(.semibold))
                        Text("\(archived.count)").font(.callout).foregroundStyle(.secondary)
                        Spacer()
                    }
                    .padding(.horizontal, 18).padding(.vertical, 11).contentShape(Rectangle())
                }
                .buttonStyle(.plain).foregroundStyle(.secondary)
                if showArchived { ForEach(archived) { m in row(m) } }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(Color.primary.opacity(0.035)))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(Color.primary.opacity(0.06)))
    }

    func header(_ title: String, count: Int) -> some View {
        HStack(spacing: 6) {
            Text(title).font(.callout.weight(.semibold))
            Text("\(count)").font(.callout).foregroundStyle(.secondary)
        }
        .padding(.horizontal, 18).padding(.top, 14).padding(.bottom, 6)
    }

    func row(_ m: Meeting) -> some View {
        VStack(spacing: 0) {
            Divider()
            HStack(spacing: 4) {
                Button { open(m) } label: {
                    HStack(alignment: .top, spacing: 14) {
                        Text(m.group == .yesterday ? String(m.when.suffix(5)) : m.shortWhen)
                            .font(.callout).monospacedDigit().foregroundStyle(.secondary).frame(width: 52, alignment: .leading)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(m.title).font(.body.weight(.medium)).foregroundStyle(m.titled ? .primary : .secondary).lineLimit(2)
                            Text([m.kind == "memo" ? "Voice memo" : "", m.durationText].filter { !$0.isEmpty }.joined(separator: " · "))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if let s = MeetingRow(m: m, running: running == m.path).status { Badge(text: s.0, color: s.1) }
                    }
                    .padding(.leading, 18).padding(.vertical, 12).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                if let edit, !m.isRecording {
                    // The same actions as a right-click, where they can be seen.
                    Menu { RowMenu(m: m, edit: edit, showOpen: true) } label: {
                        Image(systemName: "ellipsis").frame(width: 26, height: 26).contentShape(Rectangle())
                    }
                    .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
                    .help("Open, rename, archive, generate notes or move to the Trash")
                }
            }
            .padding(.trailing, 12)
            .contextMenu { if let edit { RowMenu(m: m, edit: edit, showOpen: true) } }
        }
    }
}

/// Right-hand card: which models are doing the work, and that it stays local.
struct OnThisMacCard: View {
    let info: Info?
    let count: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if let info {
                line(info.speech_model, "speech to text", ok: info.hushscribe_installed)
                line(info.notes_model, "notes", ok: info.notes_model_available)
                line("\(count)", count == 1 ? "meeting with notes" : "meetings with notes", ok: nil)
                Divider()
                Label(info.hushscribe_no_audio_build ? "Everything stays on this Mac. No audio is saved." : "Everything stays on this Mac.",
                      systemImage: "lock.shield").font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                if !info.notes_model_available {
                    Text("The notes model is not downloaded. In Terminal: ollama pull \(info.notes_model)").font(.caption).foregroundStyle(.orange)
                        .fixedSize(horizontal: false, vertical: true)
                }
                if info.auto_record {
                    Label("Auto-capture is on", systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange)
                }
            } else {
                Text("Checking models…").font(.callout).foregroundStyle(.secondary)
            }
        }
        .padding(20)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(Color.primary.opacity(0.035)))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(Color.primary.opacity(0.06)))
    }

    func line(_ value: String, _ label: String, ok: Bool?) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            HStack(spacing: 6) {
                Text(value).font(.title3.weight(.semibold))
                if let ok { Image(systemName: ok ? "checkmark.circle.fill" : "xmark.circle.fill").foregroundStyle(ok ? .green : .orange).font(.caption) }
            }
            Text(label).font(.callout).foregroundStyle(.secondary)
        }
    }
}
