import Foundation

/// Plain-text (Markdown) versions of what the three tabs show, for the Copy button.
enum Export {
    private static func cite(_ it: Item) -> String {
        guard let ts = it.ts, let sp = it.shownSpeaker else { return "" }
        return " [\(ts) \(sp)]"
    }

    private static func head(_ title: String, _ kind: String, _ when: String) -> [String] {
        ["# \(title) — \(kind)", when, ""]
    }

    private static func section(_ title: String, _ items: [Item], empty: String? = nil,
                                line: (Item) -> String = { $0.statement }) -> [String] {
        if items.isEmpty { return empty.map { ["## \(title)", $0, ""] } ?? [] }
        var out = ["## \(title)"]
        for it in items {
            out.append("- " + line(it) + cite(it))
            if let r = it.reasoning, !r.isEmpty { out.append("  " + r) }
            if let q = it.quote, !q.isEmpty { out.append("  “\(q)”") }
            for f in it.flags ?? [] { out.append("  ⚠ " + f) }
        }
        return out + [""]
    }

    private static func join(_ lines: [String]) -> String {
        lines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines) + "\n"
    }

    static func summary(_ n: Notes, title: String, when: String) -> String {
        var out = head(title, "Summary", when)
        for w in n.integrity_warnings { out.append("⚠ " + w) }
        if !n.integrity_warnings.isEmpty { out.append("") }
        out += [n.summary_md.trimmingCharacters(in: .whitespacesAndNewlines), ""]
        out += section("Decisions", n.items("decision"), empty: "No explicit decisions were made in this meeting.")
        out += section("Action items", n.items("action_item"), empty: "Nobody explicitly took on a task.") {
            "\($0.statement) (Who: \($0.owner ?? "not stated"); By: \($0.due ?? "no date given"))"
        }
        out += section("Open questions", n.items("open_question"))
        out.append("Summary written by \(n.summaryWriter) on this Mac.")
        return join(out)
    }

    /// The filing template as plain text, ready to paste into a document: the references to
    /// the transcript are left out, since they only mean something inside this app.
    static func notes(_ n: Notes, title: String) -> String {
        let cite = try! NSRegularExpression(pattern: #"\s*\[\d{2}:\d{2}:\d{2}[^\]\[]*\]"#)
        let body = n.notes_md ?? ""
        let clean = cite.stringByReplacingMatches(in: body, range: NSRange(location: 0, length: (body as NSString).length), withTemplate: "")
        return join(["# \(title)", clean.replacingOccurrences(of: "Transcript tab.", with: "transcript below.")])
    }

    static func analysis(_ n: Notes, title: String, when: String) -> String {
        var out = head(title, "Analysis", when)
        out += ["## What it adds up to", n.discussion_md.trimmingCharacters(in: .whitespacesAndNewlines), ""]
        out += section("Facts and announcements", n.items("key_point"))
        out += section("Main arguments", n.items("argument"))
        out += section("Objections", n.items("objection"))
        out += section("Qualifications and minority views", n.items("qualification", "minority_position"))
        out += section("Proposed but not adopted", n.items("proposal_not_adopted"))
        out += section("Terms worth keeping", n.items("terminology"))
        out += section("Possibly misheard", n.items("uncertain_passage"))
        let s = n.stats
        out.append("Notes written by \(n.model) on this Mac: \(s.items_kept ?? 0) points verified, \(s.items_rejected ?? 0) claims rejected, \(s.citations_invalid ?? 0) references flagged.")
        return join(out)
    }

    /// Consecutive lines by one speaker are joined under a single "Speaker (time)" heading.
    static func transcript(_ d: Detail, title: String, when: String) -> String {
        var out = head(title, "Transcript", when)
        for w in d.warnings { out.append("⚠ " + w) }
        var last: String?
        for (i, u) in d.utterances.enumerated() {
            let intro = TranscriptContent.introduced(d.utterances, d.notes?.people ?? [], i)
            if u.speaker != last || intro != nil {
                let label = u.speaker == Palette.aside ? "You, aside (not said to the meeting)" : u.speaker
                out += ["", "\(label)\(intro.map { ", introduced as \($0)" } ?? "") (\(u.ts))"]
                last = u.speaker
            } else {
                out.append("")
            }
            out.append(u.text)
        }
        return join(out)
    }
}
