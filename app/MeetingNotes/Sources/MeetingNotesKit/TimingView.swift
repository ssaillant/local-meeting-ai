import SwiftUI

/// The Timing tab: how long the capture ran, how fast people spoke and, for a talk rehearsal
/// (one voice doing nearly all the talking), how long each part between pauses took.
struct TimingContent: View {
    let timing: Timing
    @AppStorage("lmaTalkSlotMinutes") private var slot = ""

    static func clock(_ seconds: Int) -> String {
        let s = max(0, seconds)
        return s >= 3600 ? String(format: "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60) : String(format: "%d:%02d", s / 60, s % 60)
    }

    /// "1:20 over", "0:40 under" or "on time" against the slot typed in, nil when none is given.
    static func verdict(length: Int, slotMinutes: String) -> String? {
        guard let minutes = Double(slotMinutes.replacingOccurrences(of: ",", with: ".")), minutes > 0 else { return nil }
        let diff = length - Int((minutes * 60).rounded())
        if abs(diff) < 10 { return "on time" }
        return clock(abs(diff)) + (diff > 0 ? " over" : " under")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            HStack(alignment: .top, spacing: 12) {
                tile("Length", Self.clock(timing.length))
                tile(timing.solo ? "Speaking" : "Speaking, all voices", Self.clock(timing.speaking))
                tile("Words", "\(timing.words)")
                tile("Pace", timing.wpm > 0 ? "\(timing.wpm) wpm" : "–")
            }
            if timing.solo { HStack(spacing: 10) {
                Text("Slot")
                TextField("minutes", text: $slot).textFieldStyle(.roundedBorder).frame(width: 80)
                Text("minutes").foregroundStyle(.secondary)
                if let v = Self.verdict(length: timing.length, slotMinutes: slot) {
                    Text(v).fontWeight(.semibold)
                        .foregroundStyle(v.hasSuffix("over") ? Color.red : (v == "on time" ? Color.green : Color.primary))
                }
            }
            .help("Type the time you have been given for the talk to see how far over or under this run was. The number is remembered for the next rehearsal.") }

            if timing.solo {
                section("Parts of the talk") {
                    Grid(alignment: .leading, horizontalSpacing: 18, verticalSpacing: 7) {
                        GridRow {
                            head(""); head("Starts"); head("Length"); head("Pace"); head("Opens with")
                        }
                        ForEach(Array(timing.parts.enumerated()), id: \.offset) { i, p in
                            GridRow {
                                Text("\(i + 1)").foregroundStyle(.secondary)
                                Text(Self.clock(p.at)).monospacedDigit()
                                Text(Self.clock(p.seconds)).monospacedDigit().fontWeight(.medium)
                                Text(p.wpm > 0 ? "\(p.wpm) wpm" : "–").monospacedDigit().foregroundStyle(.secondary)
                                Text(p.opening + "…").lineLimit(1)
                            }
                        }
                    }
                    Text("A new part starts after a silence of four seconds or more. Pausing between slides or sections makes the parts line up with them.")
                        .font(.footnote).foregroundStyle(.secondary).padding(.top, 4)
                }
                if !timing.pauses.isEmpty {
                    section("Longest pauses") {
                        ForEach(Array(timing.pauses.enumerated()), id: \.offset) { _, p in
                            Text("\(p.seconds) s of silence at \(Self.clock(p.at))").monospacedDigit()
                        }
                    }
                }
            } else {
                section("Who spoke for how long") {
                    Grid(alignment: .leading, horizontalSpacing: 18, verticalSpacing: 7) {
                        GridRow { head("Speaker"); head("Time"); head("Share"); head("Words"); head("Pace") }
                        ForEach(Array(timing.speakers.enumerated()), id: \.offset) { _, s in
                            GridRow {
                                Text(s.label)
                                Text(Self.clock(s.seconds)).monospacedDigit().fontWeight(.medium)
                                HStack(spacing: 6) {
                                    RoundedRectangle(cornerRadius: 3).fill(Color.accentColor.opacity(0.7))
                                        .frame(width: CGFloat(max(2, s.share)) * 1.4, height: 9)
                                    Text("\(s.share)%").monospacedDigit().foregroundStyle(.secondary)
                                }
                                Text("\(s.words)").monospacedDigit().foregroundStyle(.secondary)
                                Text(s.wpm > 0 ? "\(s.wpm) wpm" : "–").monospacedDigit().foregroundStyle(.secondary)
                            }
                        }
                    }
                }
            }
            Text(timing.exact == true
                 ? "Measured by the recorder from the first to the last word of each piece of speech; no audio is kept."
                 : "Worked out from the transcript’s clock times; no audio is kept. Totals are close; single parts and pauses are good to a few seconds. New captures are measured exactly.")
                .font(.footnote).foregroundStyle(.secondary)
        }
    }

    private func tile(_ label: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.title2.weight(.semibold)).monospacedDigit()
        }
        .padding(.horizontal, 14).padding(.vertical, 10).frame(minWidth: 120, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.09)))
    }

    private func head(_ s: String) -> some View { Text(s).font(.caption).foregroundStyle(.secondary) }

    private func section<V: View>(_ title: String, @ViewBuilder _ content: () -> V) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title).font(.headline)
            content()
        }
    }
}

extension Export {
    static func timing(_ t: Timing, title: String, when: String, slotMinutes: String) -> String {
        let c = TimingContent.clock
        var out = "# \(title)\n\(when)\n\n## Timing\n\n"
        out += "- Length: \(c(t.length))\n- Speaking: \(c(t.speaking))\n- Words: \(t.words)\n- Pace: \(t.wpm) words a minute\n"
        if t.solo, let v = TimingContent.verdict(length: t.length, slotMinutes: slotMinutes) { out += "- Against a slot of \(slotMinutes) minutes: \(v)\n" }
        if t.solo {
            out += "\n| Part | Starts | Length | Pace | Opens with |\n|---|---|---|---|---|\n"
            for (i, p) in t.parts.enumerated() { out += "| \(i + 1) | \(c(p.at)) | \(c(p.seconds)) | \(p.wpm) wpm | \(p.opening)… |\n" }
            if !t.pauses.isEmpty { out += "\nLongest pauses: " + t.pauses.map { "\($0.seconds) s at \(c($0.at))" }.joined(separator: ", ") + "\n" }
        } else {
            out += "\n| Speaker | Time | Share | Words | Pace |\n|---|---|---|---|---|\n"
            for s in t.speakers { out += "| \(s.label) | \(c(s.seconds)) | \(s.share)% | \(s.words) | \(s.wpm) wpm |\n" }
        }
        return out + (t.exact == true ? "\nTimes were measured by the recorder.\n"
                                      : "\nTimes come from the transcript's clock times and are good to a few seconds.\n")
    }
}
