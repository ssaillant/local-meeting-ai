import Foundation
import MeetingNotesKit

// Usage: LMA_DATA_DIR=<demo data> mn-snapshot <output folder>
guard CommandLine.arguments.count > 1 else {
    print("usage: mn-snapshot <output folder>")
    exit(2)
}
MeetingNotesUI.snapshot(outDir: CommandLine.arguments[1])
