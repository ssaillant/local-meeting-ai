import SwiftUI

// MARK: - One verified point, with its evidence

struct ItemCard: View {
    let item: Item
    let speakers: [String]
    var onCite: ((String) -> Void)?

    private var basisBadge: (String, Color)? {
        switch item.basis {
        case "interpretation": return ("Interpretation", .purple)
        case "inference": return ("Inference", .pink)
        case "heuristic": return ("Flagged automatically", .gray)
        default: return nil
        }
    }

    var body: some View {
        Card {
            Text(item.statement).fixedSize(horizontal: false, vertical: true)
            if let r = item.reasoning, !r.isEmpty {
                Text(r).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            if let q = item.quote, !q.isEmpty {
                HStack(alignment: .top, spacing: 8) {
                    RoundedRectangle(cornerRadius: 1.5).fill(Color.secondary.opacity(0.4)).frame(width: 3)
                    Text("“\(q)”").font(.callout).italic().foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            HStack(spacing: 6) {
                if let ts = item.ts, let sp = item.speaker {
                    CiteChip(ts: ts, speaker: sp, all: speakers, who: item.who, action: onCite)
                }
                if let b = basisBadge { Badge(text: b.0, color: b.1) }
            }
            ForEach(item.flags ?? [], id: \.self) { flag in
                Label(flag, systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

struct ItemList: View {
    let title: String
    let icon: String
    let items: [Item]
    let speakers: [String]
    var empty: String?
    var onCite: ((String) -> Void)?

    var body: some View {
        if !items.isEmpty || empty != nil {
            SectionTitle(text: title, icon: icon, count: items.isEmpty ? nil : items.count)
            if items.isEmpty, let empty {
                Text(empty).font(.callout).foregroundStyle(.secondary)
            }
            ForEach(Array(items.enumerated()), id: \.offset) { _, it in
                ItemCard(item: it, speakers: speakers, onCite: onCite)
            }
        }
    }
}

// MARK: - Summary

struct SummaryContent: View {
    let notes: Notes
    var onCite: ((String) -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if !notes.integrity_warnings.isEmpty {
                WarningBanner(title: "Worth knowing about this transcript", lines: notes.integrity_warnings)
            }
            SectionTitle(text: "Overview", icon: "text.alignleft")
            Prose(markdown: notes.summary_md, onCite: onCite)

            ItemList(title: "Decisions", icon: "checkmark.seal", items: notes.items("decision"), speakers: notes.speakers,
                     empty: "No explicit decisions were made in this meeting.", onCite: onCite)

            SectionTitle(text: "Action items", icon: "checklist", count: notes.items("action_item").isEmpty ? nil : notes.items("action_item").count)
            if notes.items("action_item").isEmpty {
                Text("Nobody explicitly took on a task.").font(.callout).foregroundStyle(.secondary)
            }
            ForEach(Array(notes.items("action_item").enumerated()), id: \.offset) { _, a in
                Card {
                    HStack(alignment: .top, spacing: 10) {
                        Image(systemName: "circle").foregroundStyle(.secondary).padding(.top, 2)
                        VStack(alignment: .leading, spacing: 6) {
                            Text(a.statement).fixedSize(horizontal: false, vertical: true)
                            HStack(spacing: 6) {
                                Badge(text: "Who: " + (a.owner ?? "not stated"), color: a.owner == nil ? .secondary : .blue)
                                Badge(text: "By: " + (a.due ?? "no date given"), color: a.due == nil ? .secondary : .red)
                                if let ts = a.ts, let sp = a.speaker { CiteChip(ts: ts, speaker: sp, all: notes.speakers, who: a.who, action: onCite) }
                            }
                            ForEach(a.flags ?? [], id: \.self) { f in
                                Label(f, systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }
                }
            }

            ItemList(title: "Open questions", icon: "questionmark.circle", items: notes.items("open_question"),
                     speakers: notes.speakers, onCite: onCite)
        }
    }
}

// MARK: - Analysis

struct AnalysisContent: View {
    let notes: Notes
    var onCite: ((String) -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            SectionTitle(text: "What it adds up to", icon: "bubble.left.and.bubble.right")
            Prose(markdown: notes.discussion_md, onCite: onCite)

            ItemList(title: "Facts and announcements", icon: "info.circle", items: notes.items("key_point"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Main arguments", icon: "lightbulb", items: notes.items("argument"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Objections", icon: "arrow.uturn.left.circle", items: notes.items("objection"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Qualifications and minority views", icon: "scalemass", items: notes.items("qualification", "minority_position"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Proposed but not adopted", icon: "xmark.circle", items: notes.items("proposal_not_adopted"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Terms worth keeping", icon: "character.book.closed", items: notes.items("terminology"), speakers: notes.speakers, onCite: onCite)
            ItemList(title: "Possibly misheard", icon: "ear.trianglebadge.exclamationmark", items: notes.items("uncertain_passage"), speakers: notes.speakers, onCite: onCite)

            Reliability(notes: notes)
        }
    }
}

struct Reliability: View {
    let notes: Notes
    var body: some View {
        SectionTitle(text: "How far to trust these notes", icon: "checkmark.shield")
        Card {
            let s = notes.stats
            Text("Every point above is tied to words found in the transcript. The “Key points” and “How the discussion went” texts are written by the model from those points and can still misstate emphasis.")
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 6) {
                Badge(text: "\(s.items_kept ?? 0) points verified", color: .green)
                Badge(text: "\(s.items_rejected ?? 0) claims rejected", color: (s.items_rejected ?? 0) > 0 ? .orange : .secondary)
                Badge(text: "\(s.citations_invalid ?? 0) references flagged", color: (s.citations_invalid ?? 0) > 0 ? .orange : .secondary)
            }
            Text(notes.summaryWriter == notes.model && notes.analysisWriter == notes.model
                 ? "Read and written by \(notes.model) on this Mac in \(s.seconds ?? 0) seconds."
                 : "Points found and checked by \(notes.model); summary written by \(notes.summaryWriter); analysis written by \(notes.analysisWriter). All on this Mac.")
                .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        }
        if !notes.rejected.isEmpty {
            Text("Claims the model made that were left out").font(.callout.weight(.semibold)).padding(.top, 4)
            ForEach(Array(notes.rejected.enumerated()), id: \.offset) { _, r in
                Card {
                    Text(r.statement).font(.callout).strikethrough(color: .secondary).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    Text(r.reason ?? "Could not be verified").font(.caption).foregroundStyle(.orange)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }
}

// MARK: - Transcript

struct UtteranceRow: View {
    let u: Utterance
    let speakers: [String]
    let highlighted: Bool
    let showSpeaker: Bool
    var introduced: String?

    var body: some View {
        let color = Palette.color(for: u.speaker, in: speakers)
        let aside = u.speaker == Palette.aside
        HStack(alignment: .top, spacing: 10) {
            Text(shortTime(u.ts)).font(.caption).monospacedDigit().foregroundStyle(.tertiary).frame(width: 38, alignment: .trailing).padding(.top, 3)
            RoundedRectangle(cornerRadius: 1.5).fill(color).frame(width: 3)
            VStack(alignment: .leading, spacing: 2) {
                if let introduced {
                    Label("\(introduced) · as introduced", systemImage: "person.wave.2").font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary).help("Taken from what was said at this point, not from the voice.")
                }
                if showSpeaker {
                    Text(aside ? "You, aside · not said to the meeting" : u.speaker).font(.caption.weight(.semibold)).foregroundStyle(color)
                }
                Text(u.text).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                    .foregroundStyle(aside ? .secondary : .primary).font(aside ? .callout : .body)
            }
        }
        .padding(.vertical, 5).padding(.horizontal, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 8).fill(highlighted ? Color.yellow.opacity(0.25) : .clear))
    }
}

struct TranscriptContent: View {
    let utterances: [Utterance]
    let speakers: [String]
    var warnings: [String] = []
    var highlight: String?
    var filter: String = ""
    var people: [Person] = []

    var rows: [(Int, Utterance)] {
        let all = Array(utterances.enumerated())
        guard !filter.isEmpty else { return all.map { ($0.offset, $0.element) } }
        return all.filter { $0.element.text.localizedCaseInsensitiveContains(filter) || $0.element.speaker.localizedCaseInsensitiveContains(filter) }
            .map { ($0.offset, $0.element) }
    }

    /// The person introduced at this paragraph. Where several paragraphs share a time
    /// (a chair's hand-over and the reply), the name belongs to the last of them.
    func introduced(_ index: Int, _ u: Utterance) -> String? {
        TranscriptContent.introduced(utterances, people, index)
    }

    static func introduced(_ utterances: [Utterance], _ people: [Person], _ index: Int) -> String? {
        let u = utterances[index]
        guard u.speaker != "You", u.speaker != Palette.aside else { return nil }
        if let next = utterances[(index + 1)...].first(where: { $0.speaker != Palette.aside }), next.ts == u.ts { return nil }
        return people.first(where: { $0.ts == u.ts })?.name
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            if !warnings.isEmpty {
                WarningBanner(title: "Worth knowing about this transcript", lines: warnings).padding(.bottom, 8)
            }
            ForEach(rows, id: \.0) { index, u in
                UtteranceRow(u: u, speakers: speakers, highlighted: u.ts == highlight,
                             showSpeaker: !filter.isEmpty || index == 0 || utterances[index - 1].speaker != u.speaker,
                             introduced: introduced(index, u))
                    .id("\(u.ts)#\(index)")
            }
            if rows.isEmpty { Text("No lines match “\(filter)”.").foregroundStyle(.secondary).padding() }
        }
    }
}
