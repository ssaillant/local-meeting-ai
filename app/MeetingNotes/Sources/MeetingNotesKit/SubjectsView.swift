import SwiftUI

/// The index of subjects across meetings: headings on the left, and on the right what each
/// meeting said about the chosen one. Every line opens the transcript where it was said.
struct SubjectsPage: View {
    @EnvironmentObject var state: AppState
    @State private var chosen: String?
    @State private var filter = ""
    /// Off unless switched on: headings that only one meeting was filed under are left out.
    @AppStorage("lmaShowSingleSubjects") private var showSingle = false

    private var shown: [SubjectIndex.Subject] {
        SubjectsPage.visible(state.subjects?.subjects ?? [], filter: filter, showSingle: showSingle)
    }

    /// Without a search: the headings shared by several meetings, plus the one-meeting headings
    /// when asked for (and always when nothing is shared yet). A search looks through all of them.
    static func visible(_ all: [SubjectIndex.Subject], filter: String, showSingle: Bool) -> [SubjectIndex.Subject] {
        let q = filter.trimmingCharacters(in: .whitespaces).lowercased()
        guard !q.isEmpty else {
            let shared = all.filter { $0.meetings > 1 }
            return showSingle || shared.isEmpty ? all : shared
        }
        return all.filter { s in
            s.name.lowercased().contains(q) || s.entries.contains { e in
                e.meeting.lowercased().contains(q) || e.topics.contains { t in
                    t.title.lowercased().contains(q) || t.summary.lowercased().contains(q)
                        || t.points.contains { $0.text.lowercased().contains(q) }
                }
            }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            SubjectsHeader(filter: $filter, showSingle: $showSingle).padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
            Divider()
            if let index = state.subjects, !index.subjects.isEmpty {
                HStack(spacing: 0) {
                    ScrollView {
                        SubjectList(subjects: shown, chosen: current?.name) { chosen = $0 }.padding(10)
                    }
                    .frame(width: 250)
                    Divider()
                    ScrollView {
                        if let s = current {
                            SubjectDetail(subject: s, choose: { chosen = $0 }, open: { state.open(sha: $0, at: $1) })
                                .padding(22).frame(maxWidth: .infinity, alignment: .leading)
                        }
                    }
                }
            } else {
                SubjectsEmpty(index: state.subjects).padding(28).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
        }
        .onAppear { state.loadSubjects() }
    }

    private var current: SubjectIndex.Subject? {
        shown.first(where: { $0.name == chosen }) ?? shown.first
    }
}

struct SubjectsHeader: View {
    @EnvironmentObject var state: AppState
    @Binding var filter: String
    @Binding var showSingle: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                Text("Subjects").font(.title.weight(.semibold))
                Spacer()
                TextField("Search subjects and points", text: $filter).textFieldStyle(.roundedBorder).frame(width: 240)
                if let index = state.subjects, index.pending > 0 || state.subjectsUpdating {
                    Button(state.subjectsUpdating ? "Filing…" : "File \(index.pending) new meeting\(index.pending == 1 ? "" : "s")") { state.updateSubjects() }
                        .disabled(state.subjectsUpdating)
                        .help("The local model files each meeting’s topics under subject headings. It takes a few seconds per meeting.")
                }
            }
            if let index = state.subjects {
                Text("\(index.indexed) meeting\(index.indexed == 1 ? "" : "s") indexed. Headings are chosen by the local model; everything under them is copied from each meeting’s verified notes.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            if let index = state.subjects {
                let single = index.subjects.filter { $0.meetings <= 1 }.count
                if single > 0, single < index.subjects.count {
                    Toggle("Show the \(single) subject\(single == 1 ? "" : "s") that came up in one meeting only", isOn: $showSingle)
                        .toggleStyle(.checkbox).font(.callout)
                        .help("Hidden unless ticked. Searching always looks through them too.")
                }
            }
            if let m = state.subjectsMessage { Text(m).font(.callout).foregroundStyle(.orange) }
        }
    }
}

struct SubjectList: View {
    let subjects: [SubjectIndex.Subject]
    let chosen: String?
    let choose: (String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            ForEach(subjects) { s in
                Button { choose(s.name) } label: {
                    HStack {
                        Text(s.name).lineLimit(1)
                        Spacer()
                        Text("\(s.meetings)").monospacedDigit().foregroundStyle(.secondary)
                    }
                    .padding(.horizontal, 10).padding(.vertical, 6)
                    .background(RoundedRectangle(cornerRadius: 7).fill(s.name == chosen ? Color.accentColor.opacity(0.16) : .clear))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help("\(s.meetings) meeting\(s.meetings == 1 ? "" : "s")")
            }
            if subjects.isEmpty { Text("Nothing matches.").foregroundStyle(.secondary).padding(10) }
        }
    }
}

struct SubjectDetail: View {
    let subject: SubjectIndex.Subject
    let choose: (String) -> Void
    let open: (String, String) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 6) {
                Text(subject.name).font(.title2.weight(.semibold))
                if !subject.see_also.isEmpty {
                    HStack(spacing: 6) {
                        Text("See also").font(.callout).foregroundStyle(.secondary)
                        ForEach(subject.see_also, id: \.self) { other in
                            Button(other) { choose(other) }.buttonStyle(.link).font(.callout)
                        }
                    }
                }
            }
            ForEach(subject.entries, id: \.self) { e in
                VStack(alignment: .leading, spacing: 8) {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text(e.meeting).font(.headline)
                        Text(e.date).font(.callout).foregroundStyle(.secondary)
                    }
                    ForEach(e.topics, id: \.self) { t in
                        VStack(alignment: .leading, spacing: 5) {
                            HStack(alignment: .firstTextBaseline, spacing: 6) {
                                Text(t.title).fontWeight(.medium)
                                CiteButton(ts: t.ts) { open(e.sha, t.ts) }
                            }
                            if !t.summary.isEmpty { Text(t.summary).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
                            ForEach(t.points, id: \.self) { p in
                                HStack(alignment: .firstTextBaseline, spacing: 6) {
                                    Badge(text: p.kind, color: Self.color(p.kind))
                                    Text(Self.line(p)).fixedSize(horizontal: false, vertical: true)
                                    if let ts = p.ts, !ts.isEmpty { CiteButton(ts: ts) { open(e.sha, ts) } }
                                }
                            }
                        }
                        .padding(.leading, 10)
                    }
                }
                .padding(14).frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.07)))
            }
        }
    }

    static func line(_ p: SubjectIndex.Point) -> String {
        var extra: [String] = []
        if let o = p.owner, !o.isEmpty { extra.append(o) }
        if let d = p.due, !d.isEmpty { extra.append("due \(d)") }
        return p.text + (extra.isEmpty ? "" : " (" + extra.joined(separator: ", ") + ")")
    }

    static func color(_ kind: String) -> Color {
        switch kind {
        case "Decided": return .green
        case "Action", "Deadline": return .blue
        case "Open": return .orange
        case "Objection", "Minority view", "Not adopted": return .purple
        default: return .secondary
        }
    }
}

/// A time reference that opens the transcript at that moment.
struct CiteButton: View {
    let ts: String
    let action: () -> Void
    var body: some View {
        Button(action: action) {
            Text(ts).font(.caption.monospacedDigit()).foregroundStyle(Color.accentColor)
        }
        .buttonStyle(.plain).help("Open the transcript at \(ts)")
    }
}

struct SubjectsEmpty: View {
    @EnvironmentObject var state: AppState
    let index: SubjectIndex?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if index == nil {
                Text("Loading…").foregroundStyle(.secondary)
            } else if (index?.pending ?? 0) > 0 {
                Text("No meeting has been filed yet.").font(.headline)
                Text("Use the button above to file the meetings that already have notes. New notes are filed by themselves.")
                    .foregroundStyle(.secondary)
            } else {
                Text("Nothing to index yet.").font(.headline)
                Text("Once a meeting has notes, its topics are filed here under subject headings, so you can see what every meeting said about the same subject.")
                    .foregroundStyle(.secondary)
            }
        }
    }
}
