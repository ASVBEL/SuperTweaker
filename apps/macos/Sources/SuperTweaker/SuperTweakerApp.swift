import SwiftUI
import AppKit
import Darwin

@main
struct SuperTweakerApp: App {
    init() {
        if geteuid() == 0 {
            fputs("SuperTweaker must not run as root.\n", stderr)
            exit(1)
        }
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .frame(minWidth: 900, minHeight: 600)
        }
        .defaultSize(width: 1100, height: 720)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("About SuperTweaker") {
                    NotificationCenter.default.post(name: .showAbout, object: nil)
                }
            }
        }
    }
}

extension Notification.Name {
    static let showAbout = Notification.Name("showAbout")
}

struct ContentView: View {
    @State private var engine: Engine?
    @State private var presets: [String: Preset] = [:]
    @State private var selection: String? = "quick"
    @State private var query = ""
    @State private var lang = "ru"
    @State private var errorText = ""
    @State private var loadError = ""

    var body: some View {
        NavigationSplitView {
            List(selection: $selection) {
                Text(lang == "ru" ? "Быстрая настройка" : "Quick Setup").tag("quick")
                Text(lang == "ru" ? "Подборки" : "Collections").tag("presets")
                ForEach(categories, id: \.self) { key in
                    Text(key).tag(key)
                }
                Text(lang == "ru" ? "Инструменты" : "Tools").tag("tools-page")
                Text(lang == "ru" ? "Резервные копии и откат" : "Backups & Restore").tag("backups")
                Text(lang == "ru" ? "Настройки" : "Settings").tag("settings")
                Text(lang == "ru" ? "О программе" : "About").tag("about")
            }
            .listStyle(.sidebar)
            .navigationSplitViewColumnWidth(min: 220, ideal: 240)
        } detail: {
            VStack(spacing: 0) {
                detail
                Divider()
                HStack {
                    TextField(lang == "ru" ? "Поиск" : "Search", text: $query)
                        .textFieldStyle(.roundedBorder)
                        .frame(maxWidth: 420)
                    Spacer()
                }
                .padding(8)
            }
        }
        .onAppear(perform: load)
        .onReceive(NotificationCenter.default.publisher(for: .showAbout)) { _ in
            selection = "about"
        }
    }

    private var categories: [String] {
        guard let engine else { return [] }
        let present = Set(engine.tweaks.values.compactMap { $0.ui_category })
        return ["system", "privacy", "ui-explorer", "network", "gaming", "services", "power", "cleanup", "security-update", "tools"].filter { present.contains($0) }
    }

    @ViewBuilder
    private var detail: some View {
        if !loadError.isEmpty {
            Text(loadError).padding()
        } else if selection == "about" {
            about
        } else if selection == "presets" {
            presetsView
        } else if selection == "settings" {
            Form {
                Picker(lang == "ru" ? "Язык" : "Language", selection: $lang) {
                    Text("RU").tag("ru")
                    Text("EN").tag("en")
                }
            }
            .padding()
        } else {
            tweakList
        }
    }

    private var tweakList: some View {
        let items = filteredTweaks()
        return List(items) { tweak in
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(tweak.title.text(lang))
                    if tweak.risk != "safe" {
                        Text(tweak.risk).font(.caption).foregroundStyle(.secondary)
                    }
                }
                Spacer()
                if tweak.control_type == "info" {
                    Text(lang == "ru" ? "Справка" : "Info").foregroundStyle(.secondary)
                } else if tweak.control_type == "action" || !tweak.reversible {
                    Button(lang == "ru" ? "Выполнить" : "Run") { apply(tweak, op: "apply") }
                } else {
                    Toggle("", isOn: Binding(
                        get: { false },
                        set: { on in apply(tweak, op: on ? "apply" : "restore") }
                    ))
                    .toggleStyle(.switch)
                    .labelsHidden()
                }
                Button {
                    errorText = tweak.description.text(lang) + "\n" + tweak.apply
                } label: {
                    Image(systemName: "questionmark.circle")
                }
                .buttonStyle(.borderless)
            }
            .padding(.vertical, 4)
        }
        .overlay(alignment: .bottom) {
            if !errorText.isEmpty {
                Text(errorText).font(.caption).padding(8)
            }
        }
    }

    private var presetsView: some View {
        List(["video", "gaming", "streaming", "audio", "dev", "privacy", "battery"], id: \.self) { id in
            if let preset = presets[id] {
                let ids = preset.tweaks["macos"] ?? []
                VStack(alignment: .leading) {
                    Text(preset.title.text(lang)).font(.headline)
                    Text("\(preset.summary.text(lang)) · \(ids.count)").foregroundStyle(.secondary)
                    Button(lang == "ru" ? "Показать команды" : "Show commands") {
                        errorText = ids.compactMap { engine?.tweaks[$0]?.apply }.joined(separator: "\n")
                    }
                    Button(lang == "ru" ? "Применить" : "Apply") {
                        engine?.ensureBaseline(ids: ids)
                        for tweakId in ids {
                            if let tweak = engine?.tweaks[tweakId] {
                                apply(tweak, op: "apply")
                            }
                        }
                    }
                }
                .padding(.vertical, 6)
            }
        }
    }

    private var about: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("SuperTweaker").font(.title2)
            Text("Version 3.0.0").foregroundStyle(.secondary)
            Text(lang == "ru"
                 ? "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker. Марк лично разрешил использовать идеи и наработки MakuTweaker."
                 : "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker. Mark personally gave permission to use MakuTweaker's ideas and work.")
            Link("MakuTweaker", destination: URL(string: "https://github.com/MarkAdderly/MakuTweaker")!)
            Spacer()
        }
        .padding(24)
        .frame(maxWidth: 640, alignment: .leading)
    }

    private func filteredTweaks() -> [Tweak] {
        guard let engine else { return [] }
        var items = Array(engine.tweaks.values)
        if !query.isEmpty {
            let q = query.lowercased()
            items = items.filter {
                ($0.id + $0.title.text(lang) + $0.description.text(lang) + $0.apply).lowercased().contains(q)
            }
        } else if selection == "quick", let ids = presets["quick"]?.tweaks["macos"] {
            items = items.filter { ids.contains($0.id) }
        } else if let page = selection, !["backups", "tools-page", "settings", "about", "presets"].contains(page) {
            items = items.filter { $0.ui_category == page }
        }
        return items.sorted { $0.id < $1.id }
    }

    private func apply(_ tweak: Tweak, op: String) {
        guard let engine else { return }
        let result = engine.apply(id: tweak.id, op: op)
        if result.exitCode != 0 {
            errorText = result.stderr.isEmpty ? "error" : result.stderr
        } else {
            errorText = ""
        }
    }

    private func load() {
        let catalog = findCatalog()
        do {
            let loaded = try Engine(catalogDir: catalog)
            engine = loaded
            presets = try loaded.loadPresets()
        } catch {
            loadError = error.localizedDescription
        }
    }

    private func findCatalog() -> URL {
        let cwd = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let candidates = [
            cwd.appendingPathComponent("catalog"),
            cwd.appendingPathComponent("../../catalog"),
            Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/catalog"),
        ]
        for url in candidates where FileManager.default.fileExists(atPath: url.appendingPathComponent("macos.json").path) {
            return url
        }
        return cwd.appendingPathComponent("catalog")
    }
}
