import Foundation

/// Thin wrapper around the `lma` command. All analysis stays in `lma`;
/// this app only displays its results and starts its jobs.
enum Engine {
    static var lmaPath: String = {
        let fm = FileManager.default
        var candidates: [String] = []
        if let env = ProcessInfo.processInfo.environment["LMA_BIN"] { candidates.append(env) }
        if let plist = Bundle.main.object(forInfoDictionaryKey: "LMAPath") as? String { candidates.append(plist) }
        let home = fm.homeDirectoryForCurrentUser.path
        candidates += ["\(home)/.local/bin/lma", "\(home)/Projects/local-meeting-ai/bin/lma"]
        return candidates.first { fm.isExecutableFile(atPath: $0) } ?? candidates.last!
    }()

    /// Set by the host app when it knows the recorder is idle, so that files left by an
    /// abandoned recording are reported as interrupted rather than as still recording.
    static var recorderIdle = false

    static var available: Bool { FileManager.default.isExecutableFile(atPath: lmaPath) }

    private static func makeProcess(_ args: [String]) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: lmaPath)
        p.arguments = args
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        env["PYTHONUNBUFFERED"] = "1"
        if recorderIdle { env["LMA_RECORDER_IDLE"] = "1" } else { env.removeValue(forKey: "LMA_RECORDER_IDLE") }
        p.environment = env
        p.standardInput = FileHandle.nullDevice
        return p
    }

    /// Run a JSON command and decode its output. Call off the main thread.
    static func json<T: Decodable>(_ type: T.Type, _ args: [String]) -> T? {
        let p = makeProcess(args)
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { return nil }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return try? JSONDecoder().decode(T.self, from: data)
    }

    /// Start a long-running job; `onLine` and `onExit` are delivered on the main queue.
    @discardableResult
    static func run(_ args: [String], onLine: @escaping (String) -> Void, onExit: @escaping (Int32) -> Void) -> Process? {
        let p = makeProcess(args)
        let out = Pipe()
        p.standardOutput = out
        p.standardError = out
        var buffer = Data()
        out.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            guard !chunk.isEmpty else { return }
            buffer.append(chunk)
            while let nl = buffer.firstIndex(of: 0x0A) {
                let lineData = buffer.subdata(in: buffer.startIndex..<nl)
                buffer.removeSubrange(buffer.startIndex...nl)
                if let line = String(data: lineData, encoding: .utf8) {
                    DispatchQueue.main.async { onLine(line) }
                }
            }
        }
        p.terminationHandler = { proc in
            out.fileHandleForReading.readabilityHandler = nil
            DispatchQueue.main.async { onExit(proc.terminationStatus) }
        }
        do { try p.run() } catch { return nil }
        return p
    }
}
