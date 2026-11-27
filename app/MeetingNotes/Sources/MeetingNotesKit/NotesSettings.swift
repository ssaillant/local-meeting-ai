import SwiftUI

/// Which model writes the notes, and how freely it words each tab.
struct NotesSettings: View {
    @EnvironmentObject var state: AppState
    @State private var model = ""
    @State private var summary = 0.1
    @State private var notes = 0.1
    @State private var analysis = 0.3
    @State private var reading = 0.2
    @State private var tokens = 5000.0
    @State private var error: String?
    @State private var saving = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Notes settings").font(.title2.weight(.semibold))
            Text("These apply to the summary, notes and analysis that HushScribe 2.0 generates on this Mac. Meetings already written up keep what they have until you regenerate them.")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)

            GroupBox("Model") {
                VStack(alignment: .leading, spacing: 6) {
                    Picker("Model that reads the transcript and writes the tabs", selection: $model) {
                        ForEach(state.info?.models ?? [], id: \.self) { Text($0).tag($0) }
                    }
                    Text("Any tab can still be generated again with another installed model from its Regenerate menu.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .padding(6).frame(maxWidth: .infinity, alignment: .leading)
            }

            GroupBox("Temperature · 0 is the most literal and repeatable, 1 the most varied") {
                VStack(alignment: .leading, spacing: 8) {
                    slider("Summary", $summary, "Low keeps it to what was said.")
                    slider("Notes", $notes, "Low keeps your template factual.")
                    slider("Analysis", $analysis, "A little higher gives more natural interpretation.")
                    slider("Reading and checking", $reading, "Used when the model reads the transcript and verifies claims. Best left low.")
                }
                .padding(6)
            }

            GroupBox("Length") {
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text("Most the model may write in one go")
                        Slider(value: $tokens, in: 2000...8000, step: 500)
                        Text("\(Int(tokens)) tokens").monospacedDigit().frame(width: 96, alignment: .trailing)
                    }
                    Text("About three quarters of a word per token. Higher allows longer sections but each one takes longer.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .padding(6)
            }

            if let error { Label(error, systemImage: "exclamationmark.triangle.fill").font(.callout).foregroundStyle(.orange) }
            HStack {
                Button("Restore defaults") { summary = 0.1; notes = 0.1; analysis = 0.3; reading = 0.2; tokens = 5000 }
                Spacer()
                Button("Cancel") { state.showNotesSettings = false }.keyboardShortcut(.cancelAction)
                Button(saving ? "Saving…" : "Save") { save() }
                    .buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction).disabled(saving)
            }
        }
        .padding(20)
        .frame(width: 600)
        .onAppear(perform: load)
    }

    func slider(_ title: String, _ value: Binding<Double>, _ hint: String) -> some View {
        VStack(alignment: .leading, spacing: 1) {
            HStack {
                Text(title).frame(width: 150, alignment: .leading)
                Slider(value: value, in: 0...1, step: 0.05)
                Text(String(format: "%.2f", value.wrappedValue)).monospacedDigit().frame(width: 40, alignment: .trailing)
            }
            Text(hint).font(.caption).foregroundStyle(.secondary).padding(.leading, 158)
        }
    }

    func load() {
        guard let i = state.info else { return }
        model = i.notes_model
        summary = i.summary_temperature ?? 0.1
        notes = i.notes_temperature ?? 0.1
        analysis = i.analysis_temperature ?? 0.3
        reading = i.temperature ?? 0.2
        tokens = Double(i.max_output_tokens ?? 5000)
    }

    func save() {
        guard let i = state.info else { state.showNotesSettings = false; return }
        var changes: [(String, String)] = []
        func num(_ v: Double) -> String { String(format: "%.2f", v) }
        if model != i.notes_model, !model.isEmpty { changes.append(("model", model)) }
        if num(summary) != num(i.summary_temperature ?? 0.1) { changes.append(("summary_temperature", num(summary))) }
        if num(notes) != num(i.notes_temperature ?? 0.1) { changes.append(("notes_temperature", num(notes))) }
        if num(analysis) != num(i.analysis_temperature ?? 0.3) { changes.append(("analysis_temperature", num(analysis))) }
        if num(reading) != num(i.temperature ?? 0.2) { changes.append(("temperature", num(reading))) }
        if Int(tokens) != (i.max_output_tokens ?? 5000) { changes.append(("max_output_tokens", String(Int(tokens)))) }
        guard !changes.isEmpty else { state.showNotesSettings = false; return }
        saving = true
        state.saveSettings(changes) { failure in
            saving = false
            error = failure
            if failure == nil { state.showNotesSettings = false }
        }
    }
}
