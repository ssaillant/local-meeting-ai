import AppKit
import Combine
import Foundation
import SwiftUI

enum Page: String, CaseIterable, Identifiable {
    case home = "Home"
    case meetings = "Meetings"
    case subjects = "Subjects"
    var id: String { rawValue }
    var icon: String {
        switch self {
        case .home: return "square.grid.2x2"
        case .meetings: return "person.2"
        case .subjects: return "books.vertical"
        }
    }
}

enum Tab: String, CaseIterable, Identifiable {
    case summary = "Summary"
    case notes = "Notes"
    case analysis = "Analysis"
    case transcript = "Transcript"
    case timing = "Timing"
    var id: String { rawValue }
    /// The three tabs a model writes; the transcript and its timing need no notes.
    var isNotes: Bool { self == .summary || self == .notes || self == .analysis }
}

/// A notes job waiting for the one in progress to finish (the Mac runs one model at a time).
struct QueuedJob: Identifiable, Hashable {
    let id = UUID()
    let path: String
    let sha: String
    let title: String
    let what: String            // "notes", "summary" or "analysis"
    let model: String?
    let force: Bool
}

struct RunningJob {
    let path: String
    let title: String
    let model: String
    var what = "notes"                           // "notes", "summary" or "analysis"
    var lines: [String] = []
    var started = Date()
    var step: String { lines.last(where: { !$0.trimmingCharacters(in: .whitespaces).isEmpty })?.trimmingCharacters(in: .whitespaces) ?? "Starting…" }
}

final class AppState: ObservableObject {
    @Published var meetings: [Meeting] = []
    @Published var info: Info?
    @Published var page: Page = .home
    @Published var selection: String?           // meeting path
    @Published var detail: Detail?
    @Published var detailLoading = false
    @Published var notesModel: String?          // which model's notes are shown (nil = the default model's)
    @Published var tab: Tab = .summary
    @Published var jumpTo: String?              // timestamp to highlight in the transcript
    var pendingCite: String?                    // moment to jump to once the meeting has loaded
    @Published var subjects: SubjectIndex?      // the index of subjects across meetings
    @Published var subjectsUpdating = false
    @Published var subjectsMessage: String?
    @Published var job: RunningJob?
    @Published var queue: [QueuedJob] = []
    @Published var showGlossary = false
    @Published var showNotesSettings = false
    @Published var lastError: String?
    @Published var privacy: [Check] = []
    @Published var privacyRunning = false
    @Published var engineMissing = !Engine.available

    private var recorderBusy = false            // recording, or finishing a recording
    private var idleSince = Date.distantPast
    private var watch: AnyCancellable?
    private var timer: Timer?
    private var process: Process?
    private let work = DispatchQueue(label: "lma.work", qos: .userInitiated)

    var selected: Meeting? { meetings.first { $0.path == selection } }
    var pending: [Meeting] { meetings.filter { $0.kind == "meeting" && $0.needsNotes && !$0.isIncomplete } }
    var recording: Meeting? { meetings.first { $0.isRecording } }

    /// Follow the recorder so the list reflects what is really happening.
    @MainActor func attach(_ bridge: RecorderBridge) {
        guard watch == nil else { return }
        watch = bridge.$isRecording.combineLatest(bridge.$status).sink { [weak self] recording, status in
            guard let self else { return }
            let busy = recording || status != "Ready"
            if self.recorderBusy && !busy { self.idleSince = Date() }
            self.recorderBusy = busy
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.refresh() }
            DispatchQueue.main.asyncAfter(deadline: .now() + 12) { self.refresh() }
        }
    }

    /// Only the newest unfinished file can be the live recording, and only while the
    /// recorder says it is recording; any other unfinished file was abandoned.
    private func reconcile(_ meetings: [Meeting]) -> [Meeting] {
        var live = recorderBusy
        return meetings.map { m in
            guard m.state == "in_progress" else { return m }
            if live { live = false; return m }
            var fixed = m
            fixed.state = "unfinalized"
            return fixed
        }
    }

    func start() {
        refresh()
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 6, repeats: true) { [weak self] _ in self?.refresh() }
    }

    func refresh() {
        guard Engine.available else { engineMissing = true; return }
        // Give HushScribe a few seconds to finish writing before calling a file abandoned.
        Engine.recorderIdle = watch != nil && !recorderBusy && Date().timeIntervalSince(idleSince) > 10
        work.async {
            let lib = Engine.json(Library.self, ["list-json"])
            let info = Engine.json(Info.self, ["info-json"])
            DispatchQueue.main.async {
                if let lib {
                    let fixed = self.reconcile(lib.meetings)
                    if fixed != self.meetings { self.meetings = fixed }
                    self.removeEmptyCaptures()
                }
                if let info { self.info = info }
                if self.selection == nil || !self.meetings.contains(where: { $0.path == self.selection }) {
                    // A processed file may have been renamed: follow it by content hash.
                    let old = self.detail?.path
                    self.selection = self.meetings.first(where: { $0.path == old })?.path ?? self.meetings.first?.path
                    self.loadDetail()
                }
            }
        }
    }

    private var emptiesTried: Set<String> = []

    /// Captures in which nothing was said are clutter: move them to the Trash (they can be put
    /// back). Only ones that ended a while ago, never the one being captured.
    private func removeEmptyCaptures() {
        guard MeetingNotesUI.removeEmptyCaptures, !recorderBusy else { return }
        let now = Int(Date().timeIntervalSince1970)
        for m in meetings where m.isEmpty && !m.isRecording && m.jobs.isEmpty && now - m.modified > 120
            && !emptiesTried.contains(m.path) && job?.path != m.path {
            emptiesTried.insert(m.path)
            delete(m)
        }
    }

    func select(_ path: String?) {
        guard path != selection else { return }
        selection = path
        jumpTo = nil
        tab = .summary
        notesModel = nil
        loadDetail()
    }

    func loadDetail() {
        guard let m = selected, !m.isRecording else { detail = nil; return }
        detailLoading = true
        let path = m.path
        let version = notesModel
        work.async {
            let d = Engine.json(Detail.self, ["show-json", path] + (version.map { ["--model", $0] } ?? []))
            DispatchQueue.main.async {
                if self.selection == path {
                    self.detail = d
                    self.detailLoading = false
                    if d?.notes == nil && self.tab.isNotes { self.tab = .summary }
                    if let ts = self.pendingCite { self.pendingCite = nil; self.cite(ts) }
                }
            }
        }
    }

    /// Show the notes another model wrote for the selected meeting.
    func showNotes(by model: String) {
        guard model != detail?.notes?.model else { return }
        notesModel = model
        loadDetail()
    }

    /// Jump from a citation to the cited line of the transcript.
    func cite(_ ts: String) {
        // The transcript is shown in paragraphs: go to the one that contains this moment.
        let stamps = (detail?.utterances ?? []).filter { $0.speaker != Palette.aside }.map(\.ts)
        jumpTo = stamps.last(where: { $0 <= ts }) ?? stamps.first ?? ts
        tab = .transcript
    }

    func isQueued(_ m: Meeting) -> Bool { queue.contains { $0.path == m.path || (!m.sha256.isEmpty && $0.sha == m.sha256) } }

    private func enqueue(_ m: Meeting, what: String, model: String?, force: Bool) {
        guard !queue.contains(where: { $0.path == m.path && $0.what == what && $0.model == model }) else { return }
        queue.append(QueuedJob(path: m.path, sha: m.sha256, title: m.title, what: what, model: model, force: force))
    }

    func removeQueued(_ m: Meeting) { queue.removeAll { $0.path == m.path || (!m.sha256.isEmpty && $0.sha == m.sha256) } }

    /// Start the next waiting job, if any. Called whenever a job ends.
    private func startNext() {
        guard job == nil, !queue.isEmpty else { return }
        let next = queue.removeFirst()
        // The file may have been renamed with its title since it was queued: follow its content.
        guard let m = meetings.first(where: { $0.path == next.path }) ?? meetings.first(where: { !next.sha.isEmpty && $0.sha256 == next.sha }) else {
            startNext(); return
        }
        let keep = lastError
        if next.what == "notes" { makeNotes(m, model: next.model, force: next.force) }
        else { rewrite(m, part: next.what, model: next.model ?? info?.notes_model ?? "qwen3.5:9b") }
        lastError = keep
    }

    func makeNotes(_ m: Meeting, model: String? = nil, force: Bool = false) {
        guard job == nil else { enqueue(m, what: "notes", model: model, force: force); return }
        lastError = nil
        let useModel = model ?? info?.notes_model ?? "qwen3.5:9b"
        var args = ["process", m.path, "--model", useModel]
        if force { args.append("--force") }
        job = RunningJob(path: m.path, title: m.title, model: useModel)
        let sha = m.sha256
        process = Engine.run(args, onLine: { [weak self] line in
            self?.job?.lines.append(line)
        }, onExit: { [weak self] code in
            guard let self else { return }
            let lines = self.job?.lines ?? []
            self.job = nil
            self.process = nil
            if code != 0 {
                let msg = lines.last(where: { $0.contains("✗") })?.replacingOccurrences(of: "✗", with: "").trimmingCharacters(in: .whitespaces)
                self.lastError = msg ?? "Making notes failed (code \(code))."
            } else if self.selection == m.path {
                self.notesModel = useModel      // show the version that was just written
            }
            // The transcript may have been renamed with its new title.
            self.work.async {
                let lib = Engine.json(Library.self, ["list-json"])
                DispatchQueue.main.async {
                    if let lib { self.meetings = self.reconcile(lib.meetings) }
                    if let moved = self.meetings.first(where: { $0.sha256 == sha && !sha.isEmpty }), self.selection == m.path {
                        self.selection = moved.path
                    }
                    self.loadDetail()
                    self.startNext()
                }
            }
        })
        if process == nil {
            job = nil
            lastError = "Could not start lma at \(Engine.lmaPath)."
        }
    }

    /// Write only the summary or only the analysis again, from the points already verified.
    /// Quick, because the model does not read the transcript again.
    func rewrite(_ m: Meeting, part: String, model: String, kind: String? = nil) {
        guard job == nil else { enqueue(m, what: part, model: model, force: false); return }
        lastError = nil
        var args = ["rewrite", m.path, "--part", part, "--model", model]
        if let kind { args += ["--kind", kind] }
        if let shown = detail?.notes?.model { args += ["--notes-model", shown] }
        job = RunningJob(path: m.path, title: m.title, model: model, what: part)
        process = Engine.run(args, onLine: { [weak self] line in
            self?.job?.lines.append(line)
        }, onExit: { [weak self] code in
            guard let self else { return }
            let lines = self.job?.lines ?? []
            self.job = nil
            self.process = nil
            if code != 0 {
                let msg = lines.last(where: { $0.contains("✗") })?.replacingOccurrences(of: "✗", with: "").trimmingCharacters(in: .whitespaces)
                self.lastError = msg ?? "Generating the \(part) again failed (code \(code))."
            }
            self.loadDetail()
            self.startNext()
        })
        if process == nil {
            job = nil
            lastError = "Could not start lma at \(Engine.lmaPath)."
        }
    }

    func cancelJob() { process?.interrupt() }

    /// Give a meeting a new title (renames its transcript and notes files).
    func rename(_ m: Meeting, to title: String) {
        let sha = m.sha256
        work.async {
            let r = Engine.json(PathResult.self, ["rename-json", m.path, title])
            let lib = Engine.json(Library.self, ["list-json"])
            DispatchQueue.main.async {
                if let e = r?.error { self.lastError = "Could not rename: \(e)" } else { self.lastError = nil }
                if let lib { self.meetings = self.reconcile(lib.meetings) }
                self.selection = r?.path ?? self.meetings.first(where: { !sha.isEmpty && $0.sha256 == sha })?.path ?? self.selection
                self.loadDetail()
            }
        }
    }

    /// Move a recording and everything made from it (notes, preserved original) to the Trash.
    func delete(_ m: Meeting) {
        guard job?.path != m.path else { return }
        let urls = (m.files ?? [m.path]).map { URL(fileURLWithPath: $0) }
        let sha = m.sha256
        NSWorkspace.shared.recycle(urls) { _, error in
            DispatchQueue.main.async {
                if let error { self.lastError = "Could not move to Trash: \(error.localizedDescription)" }
                self.work.async {
                    if !sha.isEmpty && error == nil { _ = Engine.json([String: Int].self, ["forget-json", sha]) }
                    let lib = Engine.json(Library.self, ["list-json"])
                    DispatchQueue.main.async {
                        if let lib { self.meetings = self.reconcile(lib.meetings) }
                        if self.selection == m.path {
                            self.detail = nil
                            self.selection = self.meetings.first?.path
                            self.loadDetail()
                        }
                    }
                }
            }
        }
    }

    /// File a meeting away (or bring it back). Nothing is deleted: it only moves to "Archived".
    func archive(_ m: Meeting, _ on: Bool) {
        work.async {
            _ = Engine.json([String: Bool].self, ["archive-json", m.path, on ? "on" : "off"])
            let lib = Engine.json(Library.self, ["list-json"])
            DispatchQueue.main.async {
                if let lib { self.meetings = self.reconcile(lib.meetings) }
            }
        }
    }

    /// Show a name in place of a speaker label for this meeting ("" clears it).
    func nameSpeaker(_ m: Meeting, label: String, name: String) {
        work.async {
            _ = Engine.json([String: [String: String]].self, ["speaker-json", m.path, label, name])
            DispatchQueue.main.async { self.loadDetail() }
        }
    }

    /// Save changed notes settings (model, temperatures, length). Returns an error message or nil.
    func saveSettings(_ changes: [(String, String)], done: @escaping (String?) -> Void) {
        work.async {
            var failure: String?
            for (key, value) in changes {
                let r = Engine.json(SetResult.self, ["config-set", key, value])
                if r?.ok != true { failure = r?.error ?? "Could not save \(key)."; break }
            }
            let info = Engine.json(Info.self, ["info-json"])
            DispatchQueue.main.async {
                if let info { self.info = info }
                done(failure)
            }
        }
    }

    // MARK: Glossary (words the recogniser gets wrong)

    var glossaryPath: String? { info.map { $0.data_dir + "/config/glossary.txt" } }

    func glossaryText() -> String {
        guard let p = glossaryPath, let t = try? String(contentsOfFile: p, encoding: .utf8) else {
            return "# Words the speech recogniser gets wrong, and what was meant.\n# One per line:   heard = meant\n\n"
        }
        return t
    }

    func saveGlossary(_ text: String) {
        guard let p = glossaryPath else { return }
        do {
            try FileManager.default.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try (text.hasSuffix("\n") ? text : text + "\n").write(toFile: p, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: p)
            lastError = nil
        } catch { lastError = "Could not save the glossary: \(error.localizedDescription)" }
        loadDetail()        // corrections show in the transcript straight away
    }

    func addCorrection(heard: String, meant: String) {
        let h = heard.trimmingCharacters(in: .whitespacesAndNewlines), m = meant.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !h.isEmpty, !m.isEmpty, !h.contains("="), !h.contains("\n"), !m.contains("\n") else { return }
        let text = glossaryText()
        saveGlossary((text.hasSuffix("\n") ? text : text + "\n") + "\(h) = \(m)\n")
    }

    func runPrivacyCheck() {
        privacyRunning = true
        work.async {
            let info = Engine.json(Info.self, ["info-json", "--verify"])
            DispatchQueue.main.async {
                self.privacy = info?.verify ?? []
                self.privacyRunning = false
            }
        }
    }

    /// Open the meeting with this content hash at a moment of its transcript (from the subject index).
    func open(sha: String, at ts: String) {
        guard let m = meetings.first(where: { $0.sha256 == sha }) else {
            lastError = "That meeting's transcript is no longer in the library."
            return
        }
        page = .meetings
        if selection == m.path, detail != nil { cite(ts); return }
        pendingCite = ts
        select(m.path)
    }

    /// The index of subjects across meetings, as it stands (no model is used).
    func loadSubjects() {
        work.async {
            let doc = Engine.json(SubjectIndex.self, ["index-json"])
            DispatchQueue.main.async { self.subjects = doc }
        }
    }

    /// File the meetings that are not in the index yet. One model runs at a time, so this
    /// waits its turn like notes do: if something else is running it says so.
    func updateSubjects() {
        guard !subjectsUpdating else { return }
        subjectsUpdating = true
        subjectsMessage = nil
        var last = ""
        let started = Engine.run(["index"], onLine: { last = $0 }, onExit: { code in
            self.subjectsUpdating = false
            self.subjectsMessage = code == 0 ? nil
                : (code == 3 ? "Notes are being written now. Try again when they are finished." : (last.isEmpty ? "Could not update the index." : last))
            self.loadSubjects()
        })
        if started == nil { subjectsUpdating = false; subjectsMessage = "Could not start the update." }
    }

    /// Open a meeting in the Meetings page.
    func open(_ m: Meeting) {
        select(m.path)
        page = .meetings
    }

    func reveal(_ path: String) {
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }
}
