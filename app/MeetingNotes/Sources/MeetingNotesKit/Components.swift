import SwiftUI

enum Palette {
    static let speakers: [Color] = [.blue, .orange, .purple, .teal, .pink, .indigo, .brown, .mint]

    static let aside = "You (aside)"

    static func color(for speaker: String, in all: [String]) -> Color {
        if speaker == "You" { return .accentColor }
        if speaker == aside { return .gray }
        let others = all.filter { $0 != "You" }
        let i = others.firstIndex(of: speaker) ?? abs(speaker.hashValue)
        return speakers[(i + 1) % speakers.count]
    }
}

func shortTime(_ ts: String) -> String {
    let p = ts.split(separator: ":")
    return p.count == 3 ? "\(p[0]):\(p[1])" : ts
}

/// A small tappable "14:05 · Speaker 2" reference that jumps to the transcript.
struct CiteChip: View {
    let ts: String
    let speaker: String
    var all: [String] = []
    var who: String?
    var action: ((String) -> Void)?

    var body: some View {
        Button(action: { action?(ts) }) {
            HStack(spacing: 4) {
                Circle().fill(Palette.color(for: speaker, in: all)).frame(width: 6, height: 6)
                Text("\((who?.isEmpty == false) ? who! : speaker) · \(shortTime(ts))").font(.caption).monospacedDigit().lineLimit(1)
            }
            .padding(.horizontal, 7).padding(.vertical, 3)
            .background(Capsule().fill(Color.primary.opacity(0.07)))
        }
        .buttonStyle(.plain)
        .help((who?.isEmpty == false) ? "Named in the meeting; transcribed under the label “\(speaker)”. Click to show the line."
                                      : "Show this line in the transcript")
    }
}

struct Badge: View {
    let text: String
    var color: Color = .secondary
    var body: some View {
        Text(text).font(.caption2.weight(.medium))
            .padding(.horizontal, 6).padding(.vertical, 2)
            .foregroundStyle(color)
            .background(Capsule().fill(color.opacity(0.14)))
    }
}

struct Card<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 8) { content }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color.primary.opacity(0.045)))
    }
}

struct SectionTitle: View {
    let text: String
    var icon: String?
    var count: Int?
    var body: some View {
        HStack(spacing: 6) {
            if let icon { Image(systemName: icon).foregroundStyle(.secondary) }
            Text(text).font(.title3.weight(.semibold))
            if let count { Text("\(count)").font(.callout).foregroundStyle(.secondary) }
        }
        .padding(.top, 6)
    }
}

struct WarningBanner: View {
    let title: String
    let lines: [String]
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(title, systemImage: "exclamationmark.triangle.fill").font(.callout.weight(.semibold)).foregroundStyle(.orange)
            ForEach(lines, id: \.self) { Text($0).font(.callout).fixedSize(horizontal: false, vertical: true) }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.orange.opacity(0.12)))
    }
}

// MARK: - Lightweight rendering of the model's Markdown prose

enum Block: Hashable {
    case heading(String)
    case bullet(String)
    case para(String)
}

enum MarkdownLite {
    static let cite = try! NSRegularExpression(pattern: #"\[(\d{2}:\d{2}:\d{2})([^\]\[]*)\]"#)

    static func blocks(_ md: String) -> [Block] {
        var out: [Block] = []
        var para: [String] = []
        func flush() {
            if !para.isEmpty { out.append(.para(para.joined(separator: " "))); para = [] }
        }
        for raw in md.components(separatedBy: "\n") {
            let line = raw.trimmingCharacters(in: .whitespaces)
            if line.isEmpty { flush(); continue }
            if line.hasPrefix("#") {
                flush()
                out.append(.heading(line.trimmingCharacters(in: CharacterSet(charactersIn: "# "))))
            } else if line.hasPrefix("* ") || line.hasPrefix("- ") || line.hasPrefix("• ") {
                flush()
                out.append(.bullet(String(line.dropFirst(2)).trimmingCharacters(in: .whitespaces)))
            } else {
                para.append(line)
            }
        }
        flush()
        return out
    }

    /// Turn "[14:05:21 Speaker 2]" into a link the app intercepts.
    static let grouped = try! NSRegularExpression(pattern: #"[;,]\s*(?=\d{2}:\d{2}:\d{2})"#)

    static func inline(_ raw: String) -> AttributedString {
        // "[14:02:39 A; 14:05:55 B]" -> "[14:02:39 A] [14:05:55 B]"
        var text = raw
        let whole = raw as NSString
        for m in cite.matches(in: raw, range: NSRange(location: 0, length: whole.length)).reversed() {
            let inner = whole.substring(with: m.range) as NSString
            let fixed = grouped.stringByReplacingMatches(in: inner as String, range: NSRange(location: 0, length: inner.length), withTemplate: "] [")
            text = (text as NSString).replacingCharacters(in: m.range, with: fixed)
        }
        let ns = text as NSString
        var result = ""
        var last = 0
        for m in cite.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            result += ns.substring(with: NSRange(location: last, length: m.range.location - last))
            let ts = ns.substring(with: m.range(at: 1))
            var rest = ns.substring(with: m.range(at: 2)).trimmingCharacters(in: .whitespaces)
            let flagged = rest.contains("⚠")
            if let cut = rest.range(of: "⚠") { rest = String(rest[..<cut.lowerBound]).trimmingCharacters(in: .whitespaces) }
            let label = (flagged ? "⚠ " : "") + ([rest, shortTime(ts)].filter { !$0.isEmpty }.joined(separator: " "))
            result += "[\(label)](lmacite://t/\(ts.replacingOccurrences(of: ":", with: "-")))"
            last = m.range.location + m.range.length
        }
        result += ns.substring(from: last)
        let opts = AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        return (try? AttributedString(markdown: result, options: opts)) ?? AttributedString(text)
    }
}

struct Prose: View {
    let markdown: String
    var onCite: ((String) -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            ForEach(Array(MarkdownLite.blocks(markdown).enumerated()), id: \.offset) { _, block in
                switch block {
                case .heading(let t):
                    Text(t).font(.headline).padding(.top, 6)
                case .bullet(let t):
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text("•").foregroundStyle(.secondary)
                        Text(MarkdownLite.inline(t)).fixedSize(horizontal: false, vertical: true)
                    }
                case .para(let t):
                    Text(MarkdownLite.inline(t)).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .lineSpacing(3)
        .tint(.accentColor)
        .environment(\.openURL, OpenURLAction { url in
            if url.scheme == "lmacite" {
                onCite?(url.lastPathComponent.replacingOccurrences(of: "-", with: ":"))
                return .handled
            }
            return .systemAction
        })
    }
}
