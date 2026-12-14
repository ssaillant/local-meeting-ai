import AppKit
import SwiftUI

/// Renders the main views to PNG files so the interface can be checked
/// without a screen (uses LMA_DATA_DIR for its data).
enum Snapshot {
    @MainActor static func save<V: View>(_ view: V, _ name: String, width: CGFloat, dir: String, dark: Bool = false) {
        let framed = view.frame(width: width).padding(20)
            .background(dark ? Color(white: 0.12) : Color.white)
            .environment(\.colorScheme, dark ? .dark : .light)
        let r = ImageRenderer(content: framed)
        r.scale = 2
        guard let img = r.nsImage, let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
              let png = rep.representation(using: .png, properties: [:]) else {
            print("could not render \(name)"); return
        }
        try? png.write(to: URL(fileURLWithPath: dir).appendingPathComponent(name + ".png"))
        print("wrote \(name).png \(Int(img.size.width))x\(Int(img.size.height))")
    }

    static func run(outDir: String) {
        try? FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)
        guard let lib = Engine.json(Library.self, ["list-json"]) else { print("list-json failed (\(Engine.lmaPath))"); return }
        let info = Engine.json(Info.self, ["info-json"])
        // The selector reads this process's own preferences and the card reads the recorder's:
        // make the selector show the model the card names.
        if let info {
            UserDefaults.standard.set(info.speech_model.contains("v2"), forKey: MeetingNotesUI.englishOnlyKey)
        }
        defer { UserDefaults.standard.removeObject(forKey: MeetingNotesUI.englishOnlyKey) }
        MainActor.assumeIsolated {
            let state = AppState()
            state.meetings = lib.meetings
            state.info = info
            let idle = RecorderBridge()
            let rec = RecorderBridge()
            rec.isRecording = true
            // Home, laid out as in the window but without the scroll view.
            func home(_ bridge: RecorderBridge, past: Bool) -> some View {
                HStack(spacing: 0) {
                    Sidebar(bridge: bridge).frame(height: 620)
                    HStack(alignment: .top, spacing: 22) {
                        VStack(alignment: .leading, spacing: 18) {
                            Text("Home").font(.largeTitle.weight(.semibold))
                            RecorderBanner(bridge: bridge)
                            SpeechModelRow(bridge: bridge)
                            NotesStatus(state: state)
                            MeetingsCard(meetings: lib.meetings, running: nil, open: { _ in })
                        }
                        OnThisMacCard(info: info, count: lib.meetings.filter { $0.hasNotes }.count).frame(width: 250).padding(.top, 58)
                    }
                    .padding(28).frame(maxHeight: .infinity, alignment: .top)
                }
                .environmentObject(state)
            }
            save(home(idle, past: true), "1-home", width: 1120, dir: outDir)
            save(home(rec, past: true), "1-home-recording-dark", width: 1120, dir: outDir, dark: true)
            save(VStack(alignment: .leading, spacing: 6) { ForEach(lib.meetings) { MeetingRow(m: $0) } },
                 "2-meeting-list", width: 290, dir: outDir)
            // The Subjects page, when the data folder has an index.
            if let index = Engine.json(SubjectIndex.self, ["index-json"]), let first = index.subjects.first {
                state.subjects = index
                save(VStack(alignment: .leading, spacing: 0) {
                    SubjectsHeader(filter: .constant(""), showSingle: .constant(false)).padding(.horizontal, 22).padding(.top, 18).padding(.bottom, 12)
                    Divider()
                    HStack(alignment: .top, spacing: 0) {
                        SubjectList(subjects: SubjectsPage.visible(index.subjects, filter: "", showSingle: false), chosen: first.name) { _ in }.padding(10).frame(width: 250)
                        Divider()
                        SubjectDetail(subject: first, choose: { _ in }, open: { _, _ in }).padding(22).frame(maxWidth: .infinity, alignment: .leading)
                    }
                }.environmentObject(state), "9-subjects", width: 980, dir: outDir)
            }
            // The Timing tab, from made-up numbers: a rehearsal and a meeting.
            let talk = Timing(length: 1012, speaking: 931, words: 2310, wpm: 149, solo: true,
                              speakers: [.init(label: "You", seconds: 931, words: 2310, wpm: 149, share: 100)],
                              parts: [.init(at: 0, seconds: 184, words: 440, wpm: 143, opening: "Good morning and thank you for having me today"),
                                      .init(at: 192, seconds: 421, words: 1080, wpm: 154, opening: "So the first question is what the ferry timetable"),
                                      .init(at: 624, seconds: 388, words: 790, wpm: 148, opening: "Let me finish with three things we could do")],
                              pauses: [.init(at: 613, seconds: 11), .init(at: 184, seconds: 8)])
            let call = Timing(length: 1820, speaking: 1650, words: 4100, wpm: 149, solo: false,
                              speakers: [.init(label: "You", seconds: 520, words: 1250, wpm: 144, share: 32),
                                         .init(label: "Ana", seconds: 830, words: 2150, wpm: 155, share: 50),
                                         .init(label: "Speaker 3", seconds: 300, words: 700, wpm: 140, share: 18)],
                              parts: [], pauses: [])
            UserDefaults.standard.set("15", forKey: "lmaTalkSlotMinutes")
            save(TimingContent(timing: talk), "8-timing-rehearsal", width: 760, dir: outDir)
            save(TimingContent(timing: call), "8-timing-meeting", width: 760, dir: outDir, dark: true)
            UserDefaults.standard.removeObject(forKey: "lmaTalkSlotMinutes")
            if let bare = lib.meetings.first(where: { $0.needsNotes }) {
                for tab in [Tab.summary, Tab.analysis] {
                    state.tab = tab
                    save(NoNotes(m: bare, legacy: false).frame(height: 330).environmentObject(state),
                         "7-empty-\(tab.rawValue.lowercased())", width: 620, dir: outDir)
                }
                state.tab = .summary
            }
            guard let m = lib.meetings.first(where: { $0.hasNotes }), let d = Engine.json(Detail.self, ["show-json", m.path]) else {
                print("no meeting with notes to render"); return
            }
            // The text the Copy button puts on the clipboard, for each tab.
            if let n = d.notes {
                try? Export.summary(n, title: n.title, when: m.subtitle).write(toFile: outDir + "/copy-summary.txt", atomically: true, encoding: .utf8)
                try? Export.analysis(n, title: n.title, when: m.subtitle).write(toFile: outDir + "/copy-analysis.txt", atomically: true, encoding: .utf8)
            }
            try? Export.transcript(d, title: m.title, when: m.subtitle).write(toFile: outDir + "/copy-transcript.txt", atomically: true, encoding: .utf8)
            state.selection = m.path
            state.detail = d
            save(MeetingDetail(m: m, transcriptFilter: .constant("")).frame(height: 240).environmentObject(state), "6-meeting-header", width: 860, dir: outDir)
            if let n = d.notes {
                save(SummaryContent(notes: n), "3-summary", width: 740, dir: outDir)
                save(AnalysisContent(notes: n), "4-analysis", width: 740, dir: outDir)
            }
            save(TranscriptContent(utterances: Array(d.utterances.prefix(14)), speakers: d.speakers,
                                   highlight: d.utterances.count > 5 ? d.utterances[5].ts : nil,
                                   people: d.notes?.people ?? []),
                 "5-transcript", width: 740, dir: outDir)
        }
    }
}
