// swift-tools-version: 5.9
import PackageDescription

// MeetingNotesKit holds the notes interface. It is linked into the patched
// HushScribe build (vendor/hushscribe-src) so recording and notes live in one
// app. `mn-snapshot` renders the views to PNG files for checking.
let package = Package(
    name: "MeetingNotes",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "MeetingNotesKit", targets: ["MeetingNotesKit"])
    ],
    targets: [
        .target(name: "MeetingNotesKit", path: "Sources/MeetingNotesKit"),
        .executableTarget(name: "mn-snapshot", dependencies: ["MeetingNotesKit"], path: "Sources/mn-snapshot"),
    ]
)
