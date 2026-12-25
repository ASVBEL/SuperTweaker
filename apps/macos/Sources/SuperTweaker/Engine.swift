import Foundation
import Darwin

struct LocalizedText: Codable {
    var ru: String
    var en: String
    func text(_ lang: String) -> String { lang == "en" ? (en.isEmpty ? ru : en) : (ru.isEmpty ? en : ru) }
}

struct Tweak: Codable, Identifiable {
    var id: String
    var category: String
    var ui_category: String?
    var title: LocalizedText
    var description: LocalizedText
    var risk: String
    var reversible: Bool
    var requires_restart: String
    var requires_admin: Bool?
    var check: String
    var apply: String
    var undo: String
    var check_applied: String?
    var control_type: String?
    var tags: [String]?
}

struct Preset: Codable {
    var id: String
    var title: LocalizedText
    var summary: LocalizedText
    var tweaks: [String: [String]]
}

struct CommandResult: Codable {
    var tweakId: String
    var op: String
    var exitCode: Int32
    var stdout: String
    var stderr: String
    var exceptionType: String?
    var timestamp: String
}

enum EngineError: Error {
    case message(String)
}

final class Engine {
    static let hostsStart = "# >>> SuperTweaker v3 START"
    static let hostsEnd = "# <<< SuperTweaker v3 END"

    let catalogDir: URL
    let dataDir: URL
    private(set) var tweaks: [String: Tweak] = [:]

    init(catalogDir: URL) throws {
        self.catalogDir = catalogDir
        let home = FileManager.default.homeDirectoryForCurrentUser
        self.dataDir = home.appendingPathComponent("Library/Application Support/SuperTweaker")
        try FileManager.default.createDirectory(at: dataDir.appendingPathComponent("logs"), withIntermediateDirectories: true)
        let data = try Data(contentsOf: catalogDir.appendingPathComponent("macos.json"))
        let list = try JSONDecoder().decode([Tweak].self, from: data)
        tweaks = Dictionary(uniqueKeysWithValues: list.map { ($0.id, $0) })
    }

    func loadPresets() throws -> [String: Preset] {
        let data = try Data(contentsOf: catalogDir.appendingPathComponent("presets.json"))
        return try JSONDecoder().decode([String: Preset].self, from: data)
    }

    func ensureBaseline(ids: [String]) {
        let path = dataDir.appendingPathComponent("baseline.json")
        if FileManager.default.fileExists(atPath: path.path) { return }
        var snapshot: [String: Any] = [
            "created": ISO8601DateFormatter().string(from: Date()),
            "protected": true,
            "tweaks": [:] as [String: Any],
        ]
        var saved: [String: Any] = [:]
        for id in ids {
            guard let tweak = tweaks[id] else { continue }
            let result = run(tweak.check)
            saved[id] = ["stdout": result.stdout, "exitCode": result.exitCode]
        }
        snapshot["tweaks"] = saved
        do {
            let data = try JSONSerialization.data(withJSONObject: snapshot, options: [.prettyPrinted])
            try data.write(to: path, options: .atomic)
            log(CommandResult(tweakId: "", op: "baseline", exitCode: 0, stdout: path.path, stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date())))
        } catch {
            log(CommandResult(tweakId: "", op: "baseline", exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date())))
        }
        _ = run("tmutil localsnapshot")
    }

    func apply(id: String, op: String, dryRun: Bool = false) -> CommandResult {
        guard let tweak = tweaks[id] else {
            let missing = CommandResult(tweakId: id, op: op, exitCode: 2, stdout: "", stderr: "unknown tweak id", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
            log(missing)
            return missing
        }
        if op != "status" { ensureBaseline(ids: [id]) }
        do {
            let command = try resolve(tweak: tweak, op: op)
            if dryRun {
                let preview = CommandResult(tweakId: id, op: op, exitCode: 0, stdout: command, stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
                log(preview)
                return preview
            }
            var result: CommandResult
            if command == "__hosts_apply__" {
                result = try hostsEdit(add: true)
            } else if command == "__hosts_undo__" {
                result = try hostsEdit(add: false)
            } else if tweak.requires_admin == true && geteuid() != 0 {
                result = runElevated(command)
            } else {
                result = run(command)
            }
            result.tweakId = id
            result.op = op
            log(result)
            return result
        } catch {
            let fail = CommandResult(tweakId: id, op: op, exitCode: 1, stdout: "", stderr: String(describing: error), exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
            log(fail)
            return fail
        }
    }

    private func resolve(tweak: Tweak, op: String) throws -> String {
        if op == "status" { return tweak.check }
        let command = op == "restore" ? tweak.undo : tweak.apply
        if command == "supertweaker-hosts-apply" { return "__hosts_apply__" }
        if command == "supertweaker-hosts-undo" { return "__hosts_undo__" }
        if command == "supertweaker-baseline-restore" {
            throw EngineError.message("baseline restore is handled by the engine")
        }
        if command.contains("/etc/launchd.conf") {
            throw EngineError.message("/etc/launchd.conf is not supported")
        }
        return command
    }

    func run(_ command: String) -> CommandResult {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/bash")
        proc.arguments = ["-lc", command]
        let out = Pipe()
        let err = Pipe()
        proc.standardOutput = out
        proc.standardError = err
        do {
            try proc.run()
            proc.waitUntilExit()
            let stdout = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            let stderr = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            return CommandResult(tweakId: "", op: "shell", exitCode: proc.terminationStatus, stdout: stdout, stderr: stderr, exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
        } catch {
            return CommandResult(tweakId: "", op: "shell", exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
        }
    }

    private func runElevated(_ command: String) -> CommandResult {
        let escaped = command.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        let script = "do shell script \"\(escaped)\" with administrator privileges"
        return run("osascript -e \(shellQuote(script))")
    }

    private func hostsEdit(add: Bool) throws -> CommandResult {
        let path = ProcessInfo.processInfo.environment["SUPERTWEAKER_HOSTS"] ?? "/etc/hosts"
        let url = URL(fileURLWithPath: path)
        let original = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
        var lines = original.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        if lines.last == "" { lines.removeLast() }
        let starts = lines.enumerated().filter { $0.element.trimmingCharacters(in: .whitespaces) == Self.hostsStart }.map(\.offset)
        let ends = lines.enumerated().filter { $0.element.trimmingCharacters(in: .whitespaces) == Self.hostsEnd }.map(\.offset)
        if starts.count > 1 || ends.count > 1 || (starts.count == 1) != (ends.count == 1) || (starts.count == 1 && starts[0] >= ends[0]) {
            throw EngineError.message("hosts markers are damaged or duplicated")
        }
        if starts.count == 1 {
            lines.removeSubrange(starts[0]...ends[0])
        }
        if add {
            lines.append(contentsOf: [
                Self.hostsStart,
                "0.0.0.0 vortex.data.microsoft.com",
                "0.0.0.0 settings-win.data.microsoft.com",
                Self.hostsEnd,
            ])
        }
        let body = lines.joined(separator: "\n") + "\n"
        let tmp = url.path + ".supertweaker.tmp"
        try body.write(toFile: tmp, atomically: true, encoding: .utf8)
        if geteuid() == 0 {
            _ = run("cp \(shellQuote(tmp)) \(shellQuote(path)) && rm -f \(shellQuote(tmp))")
        } else {
            _ = runElevated("cp \(shellQuote(tmp)) \(shellQuote(path)) && rm -f \(shellQuote(tmp))")
        }
        _ = runElevated("dscacheutil -flushcache; killall -HUP mDNSResponder")
        return CommandResult(tweakId: "", op: add ? "hosts-apply" : "hosts-undo", exitCode: 0, stdout: "ok", stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
    }

    private func log(_ result: CommandResult) {
        let path = dataDir.appendingPathComponent("logs/execution.jsonl")
        do {
            let data = try JSONEncoder().encode(result)
            if let line = String(data: data, encoding: .utf8) {
                if FileManager.default.fileExists(atPath: path.path) {
                    let handle = try FileHandle(forWritingTo: path)
                    try handle.seekToEnd()
                    try handle.write(contentsOf: Data((line + "\n").utf8))
                    try handle.close()
                } else {
                    try (line + "\n").write(to: path, atomically: true, encoding: .utf8)
                }
            }
        } catch {
            fputs("log failure: \(error)\n", stderr)
        }
    }

    private func shellQuote(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }
}
