import SwiftUI

/// Edit the list of words the recogniser gets wrong ("heard = meant", one per line).
struct GlossaryEditor: View {
    @EnvironmentObject var state: AppState
    @State private var text = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Glossary").font(.title2.weight(.semibold))
            Text("Words the speech recogniser keeps getting wrong, and what was meant. One per line, written as  heard = meant.  Corrections are applied when a transcript is shown and before notes are generated; the transcript files are never changed. Lines starting with # are comments.")
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            TextEditor(text: $text)
                .font(.system(.body, design: .monospaced))
                .scrollContentBackground(.hidden)
                .padding(6)
                .background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.06)))
                .frame(minHeight: 320)
            HStack {
                Text("\(text.split(separator: "\n").filter { $0.contains("=") && !$0.hasPrefix("#") }.count) corrections")
                    .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("Cancel") { state.showGlossary = false }.keyboardShortcut(.cancelAction)
                Button("Save") { state.saveGlossary(text); state.showGlossary = false }
                    .buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 560, height: 520)
        .onAppear { text = state.glossaryText() }
    }
}
