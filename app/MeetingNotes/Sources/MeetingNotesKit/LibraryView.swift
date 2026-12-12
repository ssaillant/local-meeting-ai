import SwiftUI

struct MeetingRow: View {
    let m: Meeting
    var running = false

    var queued = false

    var status: (String, Color)? {
        if running { return ("Generating notes…", .blue) }
        if queued { return ("Queued", .blue) }
        if m.isRecording { return ("Capturing…", .red) }
        if m.isEmpty { return ("Empty", .gray) }
        if m.failed != nil { return ("Notes failed", .orange) }
        if m.isIncomplete && !m.hasNotes { return ("Interrupted", .orange) }
        if m.needsNotes { return ("Needs notes", .blue) }
        return nil
    }

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: m.kind == "memo" ? "mic" : "person.2")
                .foregroundStyle(.secondary).frame(width: 18).padding(.top, 2)
            VStack(alignment: .leading, spacing: 3) {
                Text(m.title).font(.body.weight(.medium)).lineLimit(2)
                    .foregroundStyle(m.titled ? .primary : .secondary)
                Text(m.subtitle).font(.caption).foregroundStyle(.secondary)
                if let s = status { Badge(text: s.0, color: s.1) }
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 3)
    }
}

/// Meetings page: list on the left, the selected meeting on the right.
struct MeetingsPage: View {
    @EnvironmentObject var state: AppState
    @State private var search = ""
    @State private var transcriptFilter = ""
    @State private var editing = EditRequest()

    var filtered: [Meeting] {
        search.isEmpty ? state.meetings : state.meetings.filter { $0.title.localizedCaseInsensitiveContains(search) || $0.when.contains(search) }
    }

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                HStack {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search meetings", text: $search).textFieldStyle(.plain)
                }
                .padding(8).background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.06))).padding(10)
                List(selection: Binding(get: { state.selection }, set: { state.select($0) })) {
                    let live = filtered.filter { !$0.isArchived }
                    let meetings = live.filter { $0.kind == "meeting" }
                    let memos = live.filter { $0.kind == "memo" }
                    let archived = filtered.filter { $0.isArchived }
                    ForEach(DateGroup.allCases) { group in
                        let rows = meetings.filter { $0.group == group }
                        if !rows.isEmpty {
                            Section(group.title) {
                                ForEach(rows) { m in
                                    MeetingRow(m: m, running: state.job?.path == m.path, queued: state.isQueued(m)).tag(m.path)
                                        .contextMenu { RowMenu(m: m, edit: $editing) }
                                }
                            }
                        }
                    }
                    if meetings.isEmpty && archived.isEmpty { Text("No transcripts yet").foregroundStyle(.secondary) }
                    if !memos.isEmpty {
                        Section("Voice memos") {
                            ForEach(memos) { m in
                                MeetingRow(m: m, running: state.job?.path == m.path, queued: state.isQueued(m)).tag(m.path)
                                    .contextMenu { RowMenu(m: m, edit: $editing) }
                            }
                        }
                    }
                    if !archived.isEmpty {
                        Section("Archived") {
                            ForEach(archived) { m in
                                MeetingRow(m: m, running: state.job?.path == m.path, queued: state.isQueued(m)).tag(m.path)
                                    .contextMenu { RowMenu(m: m, edit: $editing) }
                            }
                        }
                    }
                }
                .listStyle(.sidebar)
                .scrollContentBackground(.hidden)
            }
            .frame(width: 290)
            Divider()
            Group {
                if let m = state.selected {
                    MeetingDetail(m: m, transcriptFilter: $transcriptFilter)
                } else {
                    ContentUnavailableView("No meeting selected", systemImage: "person.2",
                                           description: Text("Capture a call from Home, then make notes here."))
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .editDialogs($editing)
    }
}

struct MeetingDetail: View {
    @EnvironmentObject var state: AppState
    let m: Meeting
    @Binding var transcriptFilter: String
    @State private var editing = EditRequest()
    @State private var speakerEdit: SpeakerLabel?
    @State private var speakerName = ""

    @State private var copied = false

    /// Summary, analysis and transcript in one text.
    var everything: String {
        guard let d = state.detail else { return "" }
        let title = d.notes?.title ?? m.title
        var parts: [String] = []
        if let n = d.notes {
            parts.append(Export.summary(n, title: title, when: m.datedSubtitle))
            if n.notes_md != nil { parts.append(Export.notes(n, title: title)) }
            parts.append(Export.analysis(n, title: title, when: m.datedSubtitle))
        }
        if !d.utterances.isEmpty { parts.append(Export.transcript(d, title: title, when: m.datedSubtitle)) }
        return parts.joined(separator: "\n\n---\n\n")
    }

    func copy(_ text: String, mark: Tab?) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        copied = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.6) { copied = false }
    }

    func saveFile(_ text: String) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = (state.detail?.notes?.title ?? m.title) + ".md"
        panel.canCreateDirectories = true
        panel.message = "The file contains this meeting’s content. Choose a folder that is not synced to a cloud service if that matters."
        if panel.runModal() == .OK, let url = panel.url {
            do { try text.write(to: url, atomically: true, encoding: .utf8) }
            catch { state.lastError = "Could not save the file: \(error.localizedDescription)" }
        }
    }

    var running: Bool { state.job?.path == m.path }

    /// Plain text of the tab being shown, for the Copy button.
    var copyText: String? {
        guard let d = state.detail else { return nil }
        let title = d.notes?.title ?? m.title
        switch state.tab {
        case .summary: return d.notes.map { Export.summary($0, title: title, when: m.datedSubtitle) }
        case .notes: return d.notes.flatMap { $0.notes_md == nil ? nil : Export.notes($0, title: title) }
        case .analysis: return d.notes.map { Export.analysis($0, title: title, when: m.datedSubtitle) }
        case .transcript: return d.utterances.isEmpty ? nil : Export.transcript(d, title: title, when: m.datedSubtitle)
        case .timing:
            return d.timing.map { Export.timing($0, title: title, when: m.datedSubtitle, slotMinutes: UserDefaults.standard.string(forKey: "lmaTalkSlotMinutes") ?? "") }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header.padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
            Divider()
            content
        }
        .editDialogs($editing)
        .alert("Name this speaker", isPresented: Binding(get: { speakerEdit != nil }, set: { if !$0 { speakerEdit = nil } })) {
            TextField(speakerEdit?.label ?? "Name", text: $speakerName)
            Button("Save") { if let sp = speakerEdit { state.nameSpeaker(m, label: sp.label, name: speakerName) } }
            if speakerEdit?.name.isEmpty == false {
                Button("Remove name", role: .destructive) { if let sp = speakerEdit { state.nameSpeaker(m, label: sp.label, name: "") } }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text((speakerEdit?.offer != nil ? "The name comes from an introduction in the transcript, and the voice grouping can be wrong: check it before saving. " : "")
                 + "Shown instead of “\(speakerEdit?.label ?? "")” for this meeting. The transcript file keeps its original label.")
        }
    }

    var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top) {
                Text(state.detail?.notes?.title ?? m.title).font(.title.weight(.semibold)).textSelection(.enabled)
                Spacer()
                if !m.isRecording {
                    if let text = copyText {
                        Menu {
                            Button("Copy everything (summary, analysis and transcript)") { copy(everything, mark: nil) }
                            Button("Save everything as a Markdown file…") { saveFile(everything) }
                        } label: {
                            Label(copied ? "Copied" : "Copy \(state.tab.rawValue.lowercased())",
                                  systemImage: copied ? "checkmark" : "doc.on.doc")
                        } primaryAction: {
                            copy(text, mark: state.tab)
                        }
                        .fixedSize()
                        .help("Copy the whole \(state.tab.rawValue.lowercased()) as text. The arrow copies or saves everything at once.")
                    }
                    NotesActions(m: m)
                }
                if !m.isRecording {
                    Button { editing.rename(m) } label: { Image(systemName: "pencil") }.help("Rename this meeting")
                }
                Button { state.reveal(m.path) } label: { Image(systemName: "folder") }
                    .help("Show the transcript file in Finder")
                if !m.isRecording {
                    Button { editing.delete(m) } label: { Image(systemName: "trash") }
                        .help("Move this transcript and its notes to the Trash").disabled(running)
                }
            }
            HStack(spacing: 8) {
                Text(m.subtitle).foregroundStyle(.secondary)
                ForEach(state.detail?.speaker_labels ?? [], id: \.self) { sp in
                    Button {
                        speakerName = sp.offer ?? sp.name
                        speakerEdit = sp
                    } label: {
                        HStack(spacing: 3) {
                            Badge(text: sp.shown, color: Palette.color(for: sp.shown, in: state.detail?.speakers ?? []))
                            if let offer = sp.offer {
                                Text("\(offer)?").font(.caption).foregroundStyle(.secondary).lineLimit(1)
                            }
                        }
                    }
                    .buttonStyle(.plain)
                    .help(sp.offer.map { "Introduced in the transcript as \($0). Click to check and save the name." } ?? "Click to name this speaker")
                }
            }
            .font(.callout)
            if state.isQueued(m) {
                HStack(spacing: 8) {
                    Label("Queued: starts when the notes now being generated are finished. One model runs at a time on this Mac.",
                          systemImage: "clock").font(.callout).foregroundStyle(.blue)
                    Button("Remove from queue") { state.removeQueued(m) }.controlSize(.small)
                }
            }
            if let err = state.lastError, state.selection == m.path {
                Label(err, systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange)
            }
            if !m.isRecording {
                HStack(spacing: 14) {
                    Picker("", selection: $state.tab) {
                        ForEach(Tab.allCases) { Text($0.rawValue).tag($0) }
                    }
                    .pickerStyle(.segmented).labelsHidden().frame(maxWidth: 560)
                    if let d = state.detail, d.models_done.count > 1, state.tab.isNotes {
                        Picker("Notes by", selection: Binding(get: { d.notes?.model ?? d.models_done[0] },
                                                              set: { state.showNotes(by: $0) })) {
                            ForEach(d.models_done, id: \.self) { Text($0).tag($0) }
                        }
                        .fixedSize().help("This meeting has notes from more than one model. Each set is kept separately.")
                    }
                }
            }
        }
    }

    @ViewBuilder var content: some View {
        if m.isRecording {
            ContentUnavailableView("Capture in progress", systemImage: "record.circle",
                                   description: Text("Stop the capture from Home. Notes can be made once it has finished."))
        } else if running, state.tab.isNotes, state.detail?.notes == nil {
            JobProgress(job: state.job!, cancel: state.cancelJob)
        } else if state.detailLoading && state.detail == nil {
            ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if let d = state.detail {
            switch state.tab {
            case .transcript:
                TranscriptPane(detail: d, filter: $transcriptFilter)
            case .timing:
                if let timing = d.timing, timing.length > 0 {
                    ScrollView {
                        TimingContent(timing: timing).textSelection(.enabled)
                            .padding(22).frame(maxWidth: 780, alignment: .leading).frame(maxWidth: .infinity, alignment: .leading)
                    }
                } else {
                    ContentUnavailableView("Nothing to time", systemImage: "stopwatch", description: Text("Nothing was transcribed in this capture."))
                }
            case .summary, .notes, .analysis:
                if let notes = d.notes {
                    if running, let job = state.job { JobStrip(job: job, cancel: state.cancelJob) }
                    ScrollView {
                        Group {
                            if state.tab == .summary { SummaryContent(notes: notes, onCite: state.cite) }
                            else if state.tab == .notes { TemplateNotesContent(m: m, notes: notes) }
                            else { AnalysisContent(notes: notes, onCite: state.cite) }
                        }
                        .textSelection(.enabled)
                        .padding(22).frame(maxWidth: 780, alignment: .leading).frame(maxWidth: .infinity, alignment: .leading)
                    }
                } else {
                    NoNotes(m: m, legacy: !d.notes_markdown.isEmpty)
                }
            }
        } else {
            ContentUnavailableView("This transcript could not be read", systemImage: "doc.questionmark",
                                   description: Text(m.reason))
        }
    }
}

/// The action button beside the title. It changes with the tab, because each tab is a
/// different piece of work: the summary and the analysis can each be written again on their
/// own in a few minutes, while reading the whole recording again is the slow part.
struct NotesActions: View {
    @EnvironmentObject var state: AppState
    let m: Meeting

    var body: some View {
        let models = state.info?.models ?? []
        let notes = state.detail?.notes
        let done = Set(m.jobs.filter { $0.status == "done" }.map(\.model))
        if m.hasNotes, let notes {
            Menu {
                if state.tab.isNotes {
                    let part = state.tab == .summary ? "summary" : (state.tab == .notes ? "notes" : "analysis")
                    let current = state.tab == .summary ? notes.summaryWriter : (state.tab == .notes ? notes.model : notes.analysisWriter)
                    if state.tab == .notes {
                        Section("Use the other template · a few minutes") {
                            Button("File it as an interview" + (notes.notes_kind == "interview" ? "  (current)" : "")) {
                                state.rewrite(m, part: "notes", model: notes.model, kind: "interview")
                            }
                            Button("File it as a meeting" + (notes.notes_kind == "meeting" ? "  (current)" : "")) {
                                state.rewrite(m, part: "notes", model: notes.model, kind: "meeting")
                            }
                        }
                    }
                    Section("Generate only the \(part) again · a few minutes") {
                        ForEach(models, id: \.self) { model in
                            Button("With \(model)" + (model == current ? "  (wrote this one)" : "")) {
                                state.rewrite(m, part: part, model: model)
                            }
                        }
                    }
                }
                Section("Read the whole transcript again · slow") {
                    Button("Generate summary, notes and analysis again with \(notes.model)") { state.makeNotes(m, model: notes.model, force: true) }
                    ForEach(models.filter { !done.contains($0) }, id: \.self) { model in
                        Button("Add a second set of notes from \(model)") { state.makeNotes(m, model: model, force: true) }
                    }
                }
            } label: {
                switch state.tab {
                case .summary: Label("Regenerate summary", systemImage: "arrow.clockwise")
                case .notes: Label("Regenerate notes", systemImage: "arrow.clockwise")
                case .analysis: Label("Regenerate analysis", systemImage: "arrow.clockwise")
                case .transcript, .timing: Label("Regenerate all", systemImage: "arrow.clockwise")
                }
            }
            .fixedSize()
            .help(!state.tab.isNotes ? "Read the transcript again and write new notes"
                  : "Generate this tab again from the points already checked against the transcript, or redo everything")
        } else {
            Menu {
                ForEach(models, id: \.self) { model in
                    Button(model + (model == state.info?.notes_model ? "  (default)" : "")) { state.makeNotes(m, model: model) }
                }
            } label: {
                Label(state.tab == .summary ? "Generate summary" : (state.tab == .analysis ? "Generate analysis" : (state.tab == .notes ? "Generate notes" : "Generate all")),
                      systemImage: "sparkles")
            } primaryAction: {
                state.makeNotes(m)
            }
            .fixedSize()
            .help("Read the transcript and generate its summary and analysis")
        }
    }
}

/// The Notes tab: the conversation filed in the user's own template.
struct TemplateNotesContent: View {
    @EnvironmentObject var state: AppState
    let m: Meeting
    let notes: Notes

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let md = notes.notes_md, !md.isEmpty {
                SectionTitle(text: notes.notes_kind == "interview" ? "Interview notes" : "Meeting notes", icon: "list.bullet.rectangle")
                Prose(markdown: md, onCite: state.cite)
                Text("Copy notes gives this text without the references, ready to paste into a document.")
                    .font(.caption).foregroundStyle(.secondary).padding(.top, 6)
            } else {
                ContentUnavailableView {
                    Label("No notes in your template yet", systemImage: "list.bullet.rectangle")
                } description: {
                    Text("This meeting was written up before the Notes tab existed. Generating the notes takes a few minutes: it uses the points already checked against the transcript.")
                } actions: {
                    Button("Generate the notes") { state.rewrite(m, part: "notes", model: notes.model) }
                        .buttonStyle(.borderedProminent).disabled(state.isQueued(m))
                }
                .frame(maxWidth: .infinity).padding(.top, 40)
            }
        }
    }
}

struct NoNotes: View {
    @EnvironmentObject var state: AppState
    let m: Meeting
    let legacy: Bool

    /// What this tab will hold, so the empty page says what is missing here specifically.
    var what: (title: String, icon: String, body: String) {
        if state.tab == .notes {
            return ("No notes yet", "list.bullet.rectangle",
                    "The notes file the conversation in your template. An interview gets: What they think, What they gave me that I didn’t have, What to follow up, Who they pointed me to. A meeting gets: Discussed, Decided, Actions.")
        }
        if state.tab == .analysis {
            return ("No analysis yet", "bubble.left.and.bubble.right",
                    "The analysis explains what the meeting adds up to: what was at stake, each side’s position, where people agreed and differed, what was left open and what follows. Below it are the arguments, objections and terms it rests on.")
        }
        return ("No summary yet", "text.alignleft",
                "The summary gives the outcome in a line, then the key points for each agenda item, the decisions, the action items and the open questions.")
    }

    var body: some View {
        if m.isEmpty {
            ContentUnavailableView("Nothing was captured", systemImage: "waveform.slash",
                                   description: Text("This capture was started and stopped before anything was transcribed. You can delete it with the bin button above."))
        } else {
            ContentUnavailableView {
                Label(legacy ? "Notes need refreshing" : what.title, systemImage: legacy ? "sparkles" : what.icon)
            } description: {
                Text(legacy ? "These notes were written before this view existed. Redo them to see them here."
                            : what.body + (m.isIncomplete ? "\n\nThis capture was interrupted, so the end may be missing. Notes can still be made from it." : ""))
            } actions: {
                VStack(spacing: 10) {
                    Button(legacy ? "Regenerate notes" : (state.tab == .analysis ? "Generate the analysis" : (state.tab == .notes ? "Generate the notes" : "Generate the summary"))) {
                        state.makeNotes(m, force: legacy)
                    }
                    .buttonStyle(.borderedProminent).disabled(state.isQueued(m))
                    if state.job != nil {
                        Text(state.isQueued(m) ? "Queued. It starts when the notes now being generated are finished."
                                               : "Another transcript’s notes are being generated; this one will wait its turn.")
                            .font(.caption).foregroundStyle(.blue)
                    }
                    Text("The transcript is read once, on this Mac, and the other tabs are generated in the same pass. It usually takes a quarter to a third of the meeting’s length.")
                        .font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center)
                        .frame(maxWidth: 420).fixedSize(horizontal: false, vertical: true)
                    if let f = m.failed { Text("Last attempt failed: \(f.error)").font(.caption).foregroundStyle(.orange) }
                }
            }
        }
    }
}

struct JobProgress: View {
    let job: RunningJob
    var cancel: () -> Void
    var body: some View {
        VStack(spacing: 14) {
            ProgressView().controlSize(.large)
            Text(job.what == "notes" ? "Generating notes with \(job.model)" : "Generating the \(job.what) again with \(job.model)").font(.title3.weight(.semibold))
            Text(job.step).foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth: 460)
            TimelineView(.periodic(from: .now, by: 1)) { ctx in
                let s = Int(ctx.date.timeIntervalSince(job.started))
                Text("\(s / 60):\(String(format: "%02d", s % 60)) elapsed · usually a quarter to a third of the meeting’s length")
                    .font(.caption).foregroundStyle(.tertiary).monospacedDigit()
            }
            Button("Stop", action: cancel)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

/// Shown above existing notes while another set is being written, so they stay readable.
struct JobStrip: View {
    let job: RunningJob
    var cancel: () -> Void
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                ProgressView().controlSize(.small)
                TimelineView(.periodic(from: .now, by: 1)) { ctx in
                    let s = Int(ctx.date.timeIntervalSince(job.started))
                    Text("\(job.what == "notes" ? "Generating notes" : "Generating the \(job.what) again") with \(job.model) · \(s / 60):\(String(format: "%02d", s % 60)) · \(job.step)")
                        .font(.callout).lineLimit(1).truncationMode(.tail).monospacedDigit()
                }
                Spacer()
                Button("Stop", action: cancel).controlSize(.small)
            }
            .padding(.horizontal, 22).padding(.vertical, 7)
            .background(Color.accentColor.opacity(0.08))
            Divider()
        }
    }
}

struct TranscriptPane: View {
    @EnvironmentObject var state: AppState
    let detail: Detail
    @Binding var filter: String
    @State private var fixing = false
    @State private var heard = ""
    @State private var meant = ""

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("Find in transcript", text: $filter).textFieldStyle(.plain)
                if !filter.isEmpty { Button { filter = "" } label: { Image(systemName: "xmark.circle.fill") }.buttonStyle(.plain).foregroundStyle(.secondary) }
                Text("\(detail.utterances.count) paragraphs").font(.caption).foregroundStyle(.tertiary)
                Button { heard = filter; meant = ""; fixing = true } label: { Label("Fix a word", systemImage: "character.book.closed") }
                    .controlSize(.small).help("Add a correction to the glossary: a word the recogniser keeps getting wrong, and what was meant")
            }
            .padding(.horizontal, 22).padding(.vertical, 8)
            .alert("Fix a misheard word", isPresented: $fixing) {
                TextField("As it appears (heard)", text: $heard)
                TextField("What was meant", text: $meant)
                Button("Add to glossary") { state.addCorrection(heard: heard, meant: meant) }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("From now on this is corrected in every transcript and before notes are generated. The transcript files are not changed. Edit the full list from Glossary in the sidebar.")
            }
            Divider()
            ScrollViewReader { proxy in
                ScrollView {
                    TranscriptContent(utterances: detail.utterances, speakers: detail.speakers, warnings: detail.warnings,
                                      highlight: state.jumpTo, filter: filter, people: detail.notes?.people ?? [])
                        .padding(.horizontal, 14).padding(.vertical, 12)
                        .frame(maxWidth: 820, alignment: .leading).frame(maxWidth: .infinity, alignment: .leading)
                }
                .onAppear { scroll(proxy) }
                .onChange(of: state.jumpTo) { _, _ in scroll(proxy) }
            }
        }
    }

    private func scroll(_ proxy: ScrollViewProxy) {
        guard let ts = state.jumpTo, let i = detail.utterances.firstIndex(where: { $0.ts == ts }) else { return }
        filter = ""
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
            withAnimation { proxy.scrollTo("\(ts)#\(i)", anchor: .center) }
        }
    }
}


// MARK: - Rename and delete

/// What the user asked to do to a meeting; drives the two dialogs below.
struct EditRequest {
    var renaming: Meeting?
    var deleting: Meeting?
    var title = ""
    mutating func rename(_ m: Meeting) { title = m.titled ? m.title : ""; renaming = m }
    mutating func delete(_ m: Meeting) { deleting = m }
}

struct RowMenu: View {
    let m: Meeting
    @Binding var edit: EditRequest
    var showOpen = false
    @EnvironmentObject var state: AppState
    var body: some View {
        if !m.isRecording {
            if showOpen { Button("Open") { state.open(m) } }
            if m.needsNotes {
                Button(state.isQueued(m) ? "Queued for notes" : "Generate notes") { state.makeNotes(m) }.disabled(state.isQueued(m))
            }
            if showOpen || m.needsNotes { Divider() }
            Button("Rename…") { edit.rename(m) }
            Button(m.isArchived ? "Unarchive" : "Archive") { state.archive(m, !m.isArchived) }
            Button("Show in Finder") { state.reveal(m.path) }
            Divider()
            Button("Move to Trash…", role: .destructive) { edit.delete(m) }
        }
    }
}

struct EditDialogs: ViewModifier {
    @Binding var edit: EditRequest
    @EnvironmentObject var state: AppState

    func body(content: Content) -> some View {
        content
            .alert("Rename meeting", isPresented: Binding(get: { edit.renaming != nil }, set: { if !$0 { edit.renaming = nil } })) {
                TextField("Title", text: $edit.title)
                Button("Rename") {
                    if let m = edit.renaming, !edit.title.trimmingCharacters(in: .whitespaces).isEmpty { state.rename(m, to: edit.title) }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("The transcript and notes files are renamed to match. The date and time stay in the file name.")
            }
            .confirmationDialog("Move “\(edit.deleting?.title ?? "")” to the Trash?",
                                isPresented: Binding(get: { edit.deleting != nil }, set: { if !$0 { edit.deleting = nil } }),
                                titleVisibility: .visible) {
                Button("Move to Trash", role: .destructive) { if let m = edit.deleting { state.delete(m) } }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("The transcript, its notes and its preserved original go to the Trash. You can put them back from there until the Trash is emptied.")
            }
    }
}

extension View {
    func editDialogs(_ edit: Binding<EditRequest>) -> some View { modifier(EditDialogs(edit: edit)) }
}
