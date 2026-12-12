import Foundation

struct Library: Codable {
    let data_dir: String
    let model: String
    let meetings: [Meeting]
}

struct Job: Codable, Hashable {
    let model: String
    let status: String
    let error: String
    let notes_path: String
    let structured: Bool
    let updated: String
}

/// How long ago a meeting was, in the groups Finder and Notes use.
enum DateGroup: Int, CaseIterable, Identifiable {
    case today, yesterday, week, month, earlier
    var id: Int { rawValue }
    var title: String {
        switch self {
        case .today: return "Today"
        case .yesterday: return "Yesterday"
        case .week: return "Previous 7 days"
        case .month: return "Previous 30 days"
        case .earlier: return "Earlier"
        }
    }
}

struct Meeting: Codable, Identifiable, Hashable {
    let path: String
    let name: String
    let kind: String
    let sha256: String
    var state: String
    let reason: String
    let modified: Int
    let lines: Int?
    let files: [String]?
    let when: String
    let duration: String
    let source_app: String
    let title: String
    let titled: Bool
    let jobs: [Job]
    let archived: Bool?
    var id: String { path }

    var isArchived: Bool { archived ?? false }

    var group: DateGroup {
        guard let d = date else { return .earlier }
        let cal = Calendar.current
        if cal.isDateInToday(d) { return .today }
        if cal.isDateInYesterday(d) { return .yesterday }
        let days = cal.dateComponents([.day], from: cal.startOfDay(for: d), to: cal.startOfDay(for: Date())).day ?? 999
        return days <= 7 ? .week : (days <= 30 ? .month : .earlier)
    }

    var hasNotes: Bool { jobs.contains { $0.status == "done" } }
    var failed: Job? { hasNotes ? nil : jobs.first { $0.status == "failed" } }
    var isRecording: Bool { state == "in_progress" }
    var isIncomplete: Bool { state == "unfinalized" }
    /// Started and abandoned before anything was said.
    var isEmpty: Bool { (lines ?? 1) == 0 && !isRecording }
    var needsNotes: Bool { !hasNotes && !isRecording && !isEmpty }

    var date: Date? {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm"
        return f.date(from: when)
    }

    var isToday: Bool { date.map { Calendar.current.isDateInToday($0) } ?? false }

    /// "14:02" for today, otherwise "18 Nov"
    var shortWhen: String {
        guard let d = date else { return "" }
        let f = DateFormatter()
        f.dateFormat = Calendar.current.isDateInToday(d) ? "HH:mm" : "d MMM"
        return f.string(from: d)
    }

    /// "Wed 18 Nov · 14:02"
    var whenText: String {
        let inFmt = DateFormatter()
        inFmt.locale = Locale(identifier: "en_US_POSIX")
        inFmt.dateFormat = "yyyy-MM-dd HH:mm"
        guard let d = inFmt.date(from: when) else { return when }
        let out = DateFormatter()
        out.dateFormat = Calendar.current.isDate(d, equalTo: Date(), toGranularity: .year) ? "EEE d MMM · HH:mm" : "EEE d MMM yyyy · HH:mm"
        if Calendar.current.isDateInToday(d) { out.dateFormat = "'Today' · HH:mm" }
        if Calendar.current.isDateInYesterday(d) { out.dateFormat = "'Yesterday' · HH:mm" }
        return out.string(from: d)
    }

    /// "22 min"
    var durationText: String {
        let p = duration.split(separator: ":").compactMap { Int($0) }
        guard p.count == 2 else { return "" }
        let minutes = p[0] + (p[1] >= 30 ? 1 : 0)
        return minutes < 1 ? "under a minute" : "\(minutes) min"
    }

    /// "Fri 20 Nov 2026 · 14:00 · 87 min": for text that leaves the app.
    var datedSubtitle: String {
        guard let d = date else { return subtitle }
        let out = DateFormatter()
        out.dateFormat = "EEE d MMM yyyy · HH:mm"
        return [out.string(from: d), durationText].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    var subtitle: String {
        [whenText, durationText].filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

struct Utterance: Codable, Hashable {
    let ts: String
    let speaker: String
    let text: String
}

struct Topic: Codable, Hashable {
    let title: String
    let start: String
    let summary: String
}

struct Item: Codable, Hashable {
    let type: String
    let statement: String
    let reasoning: String?
    let basis: String?
    let speaker: String?
    let ts: String?
    let quote: String?
    let owner: String?
    let due: String?
    let reason: String?
    let flags: [String]?
    let who: String?        // the person speaking, if the transcript names them
    /// Name to show for the cited line: the introduced person, else the label.
    var shownSpeaker: String? { (who?.isEmpty == false) ? who : speaker }
}

/// A point where a remote speaker was introduced by name (taken from the words).
struct Person: Codable, Hashable {
    let name: String
    let ts: String
}

struct Stats: Codable {
    let utterances: Int?
    let chunks: Int?
    let items_proposed: Int?
    let items_quote_verified: Int?
    let items_kept: Int?
    let items_auto: Int?
    let items_rejected: Int?
    let citations_valid: Int?
    let citations_invalid: Int?
    let seconds: Int?
    let llm_verify: Bool?
}

struct Notes: Codable {
    let title: String
    let model: String
    let generated: String
    let speakers: [String]
    let integrity_warnings: [String]
    let summary_md: String
    let discussion_md: String
    let topics: [Topic]
    let items: [Item]
    let rejected: [Item]
    let stats: Stats
    let people: [Person]?
    let notes_md: String?           // the filing template (interview or meeting); nil on older notes
    let notes_kind: String?
    let summary_model: String?      // set when a different model wrote that part
    let analysis_model: String?
    var summaryWriter: String { summary_model ?? model }
    var analysisWriter: String { analysis_model ?? model }

    func items(_ types: String...) -> [Item] { items.filter { types.contains($0.type) } }
}

struct SpeakerLabel: Codable, Hashable {
    let label: String      // as written in the transcript
    let name: String       // display name given by the user ("" if none)
    /// A name this voice was introduced by in the transcript, offered for the user to confirm.
    var suggested: String? = nil
    var offer: String? { name.isEmpty && suggested?.isEmpty == false ? suggested : nil }
    var shown: String { name.isEmpty ? label : name }
}

struct SetResult: Codable {
    let ok: Bool?
    let error: String?
}

struct PathResult: Codable {
    let path: String?
    let error: String?
}

struct Detail: Codable {
    let speaker_labels: [SpeakerLabel]?
    let path: String
    let speakers: [String]
    let warnings: [String]
    let utterances: [Utterance]
    let notes: Notes?
    let notes_markdown: String
    let models_done: [String]
    let timing: Timing?
}

/// Speaking time and pace, worked out from the transcript's clock times.
struct Timing: Codable {
    struct Voice: Codable { let label: String; let seconds: Int; let words: Int; let wpm: Int; let share: Int }
    struct Part: Codable { let at: Int; let seconds: Int; let words: Int; let wpm: Int; let opening: String }
    struct Pause: Codable { let at: Int; let seconds: Int }
    let length: Int
    let speaking: Int
    let words: Int
    let wpm: Int
    let solo: Bool          // one voice does nearly all the talking: a talk or its rehearsal
    let speakers: [Voice]
    let parts: [Part]
    let pauses: [Pause]
    /// True when the recorder measured each piece of speech; otherwise the times are estimates.
    var exact: Bool? = nil
}

struct Check: Codable, Hashable {
    let status: String
    let title: String
    let detail: String
}

struct Info: Codable {
    let version: String
    let data_dir: String
    let notes_model: String
    let summary_model: String?
    let analysis_model: String?
    let temperature: Double?
    let summary_temperature: Double?
    let notes_temperature: Double?
    let analysis_temperature: Double?
    let max_output_tokens: Int?
    let benchmark_model: String
    let context_tokens: Int
    let ollama_running: Bool
    let models: [String]
    let notes_model_available: Bool
    let speech_model: String
    let hushscribe_installed: Bool
    let hushscribe_no_audio_build: Bool
    let hushscribe_running: Bool
    let auto_record: Bool
    let capture: String
    let verify: [Check]
}

/// The index of subjects across meetings: under each heading, what each meeting said about it.
struct SubjectIndex: Codable {
    struct Point: Codable, Hashable {
        let kind: String
        let text: String
        let ts: String?
        let speaker: String?
        let owner: String?
        let due: String?
    }
    struct Topic: Codable, Hashable {
        let title: String
        let ts: String
        let summary: String
        let points: [Point]
    }
    struct Entry: Codable, Hashable {
        let meeting: String
        let sha: String
        let date: String
        let topics: [Topic]
    }
    struct Subject: Codable, Hashable, Identifiable {
        let name: String
        let meetings: Int
        let see_also: [String]
        let entries: [Entry]
        var id: String { name }
    }
    let indexed: Int
    let pending: Int
    let subjects: [Subject]
}
