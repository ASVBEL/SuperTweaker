#!/usr/bin/env python3
"""SuperTweaker v3 native Linux GUI (GTK4 + Libadwaita). Never run as root."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import (  # noqa: E402
    DATA_DIR,
    apply_tweak,
    capture_baseline,
    export_preset,
    import_preset,
    load_catalog,
    load_presets,
    log_event,
)

APP_ID = "io.teamofcats.SuperTweaker"
VERSION = "3.0.0"
LANG = os.environ.get("SUPERTWEAKER_LANG", "ru")

STRINGS = {
    "ru": {
        "app": "SuperTweaker",
        "quick": "Быстрая настройка",
        "presets": "Подборки",
        "backups": "Резервные копии и откат",
        "settings": "Настройки",
        "about": "О программе",
        "tools": "Инструменты",
        "search": "Поиск",
        "apply": "Применить",
        "undo": "Откатить",
        "run": "Выполнить",
        "details": "Состав / Настроить",
        "dry": "Показать команды",
        "root_refuse": "SuperTweaker нельзя запускать от root. Запустите приложение из обычной пользовательской сессии.",
        "need_root": "Нужны права root для {n} из {m} выбранных твиков",
        "credits": "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker: идея «Быстрой настройки», плотная нативная компоновка и поиск в нижней панели. Марк лично разрешил использовать идеи и наработки MakuTweaker.",
        "retry": "Повторить",
        "export_log": "Экспорт диагностического лога",
        "snapshot": "Создать снимок / baseline перед применением",
        "lang": "Язык",
        "theme": "Тема",
        "sysinfo": "Сведения о системе",
        "procs": "Процессы",
        "services": "Службы",
        "applied": "Применён",
        "error": "Ошибка",
        "info": "Справка",
    },
    "en": {
        "app": "SuperTweaker",
        "quick": "Quick Setup",
        "presets": "Collections",
        "backups": "Backups & Restore",
        "settings": "Settings",
        "about": "About",
        "tools": "Tools",
        "search": "Search",
        "apply": "Apply",
        "undo": "Undo",
        "run": "Run",
        "details": "Details / Customize",
        "dry": "Show commands",
        "root_refuse": "SuperTweaker must not run as root. Start it from a normal user session.",
        "need_root": "Root privileges are needed for {n} of {m} selected tweaks",
        "credits": "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker: Quick Setup, the dense native layout, and the bottom search bar. Mark personally gave permission to use MakuTweaker's ideas and work.",
        "retry": "Retry",
        "export_log": "Export diagnostic log",
        "snapshot": "Create a snapshot / baseline before applying",
        "lang": "Language",
        "theme": "Theme",
        "sysinfo": "System info",
        "procs": "Processes",
        "services": "Services",
        "applied": "Applied",
        "error": "Error",
        "info": "Info",
    },
}

CATEGORIES = [
    ("quick", "quick"),
    ("presets", "presets"),
    ("system", "system"),
    ("privacy", "privacy"),
    ("ui-explorer", "ui-explorer"),
    ("network", "network"),
    ("gaming", "gaming"),
    ("services", "services"),
    ("power", "power"),
    ("cleanup", "cleanup"),
    ("security-update", "security-update"),
    ("tools", "tools"),
    ("tools-page", "tools"),
    ("backups", "backups"),
    ("settings", "settings"),
    ("about", "about"),
]


def t(key: str) -> str:
    return STRINGS.get(LANG, STRINGS["ru"]).get(key, key)


def loc(value) -> str:
    if isinstance(value, dict):
        return value.get(LANG) or value.get("en") or value.get("ru") or ""
    return str(value or "")


class SuperTweakerApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.catalog = load_catalog("linux")
        self.presets = load_presets()
        self.status: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.current = "quick"
        self.query = ""
        self.baseline_ready = False

    def do_activate(self) -> None:  # noqa: N802
        if os.geteuid() == 0:
            dialog = Gtk.AlertDialog(message=t("root_refuse"))
            dialog.show()
            log_event({"op": "startup", "exitCode": 1, "stderr": "refused root GUI"})
            self.quit()
            return
        self.win = Adw.ApplicationWindow(application=self, title="SuperTweaker")
        self.win.set_default_size(1100, 720)
        self.win.set_size_request(900, 600)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title="SuperTweaker", subtitle=t("quick"))
        header.set_title_widget(self.title)
        toolbar.add_top_bar(header)

        split = Adw.NavigationSplitView()
        sidebar_page = Adw.NavigationPage(title="SuperTweaker")
        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.nav = Gtk.ListBox()
        self.nav.add_css_class("navigation-sidebar")
        self.nav.connect("row-selected", self.on_nav)
        for key, _label_key in CATEGORIES:
            if key in {"system", "privacy", "ui-explorer", "network", "gaming", "services", "power", "cleanup", "security-update", "tools"}:
                if not any(item.get("ui_category") == key for item in self.catalog):
                    continue
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=self.nav_label(key), xalign=0)
            label.set_margin_start(10)
            label.set_margin_end(10)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            row.set_child(label)
            row.nav_key = key
            self.nav.append(row)
        scroller = Gtk.ScrolledWindow()
        scroller.set_child(self.nav)
        scroller.set_vexpand(True)
        sidebar_box.append(scroller)
        sidebar_page.set_child(sidebar_box)
        split.set_sidebar(sidebar_page)

        content_page = Adw.NavigationPage(title="SuperTweaker")
        content_toolbar = Adw.ToolbarView()
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        content_toolbar.set_content(self.stack)
        search_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_bar.set_margin_start(8)
        search_bar.set_margin_end(8)
        search_bar.set_margin_top(6)
        search_bar.set_margin_bottom(6)
        self.search = Gtk.SearchEntry()
        self.search.set_hexpand(True)
        self.search.set_placeholder_text(t("search"))
        self.search.connect("search-changed", self.on_search)
        search_bar.append(self.search)
        content_toolbar.add_bottom_bar(search_bar)
        content_page.set_child(content_toolbar)
        split.set_content(content_page)
        toolbar.set_content(split)
        self.win.set_content(toolbar)
        self.rebuild()
        self.win.present()
        GLib.idle_add(self.refresh_status)

    def nav_label(self, key: str) -> str:
        labels = {
            "quick": t("quick"),
            "presets": t("presets"),
            "system": "Система и производительность" if LANG == "ru" else "System & Performance",
            "privacy": "Конфиденциальность" if LANG == "ru" else "Privacy",
            "ui-explorer": "Интерфейс" if LANG == "ru" else "UI & File Manager",
            "network": "Сеть" if LANG == "ru" else "Network",
            "gaming": "Игры и GPU" if LANG == "ru" else "Gaming & GPU",
            "services": "Службы" if LANG == "ru" else "Services",
            "power": "Питание" if LANG == "ru" else "Power",
            "cleanup": "Очистка" if LANG == "ru" else "Cleanup",
            "security-update": "Безопасность" if LANG == "ru" else "Security",
            "tools": "Каталог инструментов" if LANG == "ru" else "Tools catalog",
            "tools-page": t("tools"),
            "backups": t("backups"),
            "settings": t("settings"),
            "about": t("about"),
        }
        return labels.get(key, key)

    def on_nav(self, _box, row) -> None:
        if row is None:
            return
        self.current = row.nav_key
        self.title.set_subtitle(self.nav_label(self.current))
        self.rebuild()

    def on_search(self, entry: Gtk.SearchEntry) -> None:
        self.query = entry.get_text().strip().lower()
        self.rebuild()

    def refresh_status(self) -> bool:
        for item in self.catalog:
            if item.get("control_type") == "info":
                continue
            result = apply_tweak(item["id"], "status")
            expected = item.get("check_applied") or item.get("status_expected")
            stdout = result.get("stdout") or ""
            if expected and expected in stdout:
                self.status[item["id"]] = "applied"
            elif result.get("exitCode") not in (0, None) and item.get("requires_admin"):
                self.status[item["id"]] = "unknown"
            else:
                self.status[item["id"]] = "idle"
        self.rebuild()
        return False

    def rebuild(self) -> None:
        child = self.stack.get_child_by_name("page")
        if child is not None:
            self.stack.remove(child)
        page = self.build_page()
        self.stack.add_named(page, "page")
        self.stack.set_visible_child_name("page")

    def build_page(self) -> Gtk.Widget:
        if self.query:
            items = [item for item in self.catalog if self.matches(item)]
            return self.tweak_list(items)
        if self.current == "quick":
            ids = set(self.presets["quick"]["tweaks"]["linux"])
            items = [item for item in self.catalog if item["id"] in ids and self.status.get(item["id"]) != "applied"]
            return self.tweak_list(items, batch=True)
        if self.current == "presets":
            return self.presets_page()
        if self.current == "about":
            return self.about_page()
        if self.current == "settings":
            return self.settings_page()
        if self.current == "backups":
            return self.backups_page()
        if self.current == "tools-page":
            return self.tools_page()
        items = [item for item in self.catalog if item.get("ui_category") == self.current]
        return self.tweak_list(items)

    def matches(self, item: dict) -> bool:
        blob = " ".join(
            [
                item["id"],
                loc(item.get("title")),
                loc(item.get("description")),
                item.get("apply", ""),
                " ".join(item.get("tags") or []),
            ]
        ).lower()
        return self.query in blob

    def tweak_list(self, items: list[dict], batch: bool = False) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup()
        if batch:
            apply_btn = Gtk.Button(label=t("apply"))
            apply_btn.connect("clicked", lambda *_: self.apply_ids([i["id"] for i in items]))
            group.set_header_suffix(apply_btn)
        for item in items:
            group.add(self.tweak_row(item))
        page.add(group)
        return page

    def tweak_row(self, item: dict) -> Gtk.Widget:
        title = loc(item.get("title"))
        control = item.get("control_type") or item.get("control") or "toggle"
        if control == "info":
            row = Adw.ActionRow(title=title, subtitle=t("info"))
        elif control == "action" or not item.get("reversible"):
            row = Adw.ActionRow(title=title)
            btn = Gtk.Button(label=t("run"))
            btn.connect("clicked", lambda *_: self.apply_ids([item["id"]]))
            row.add_suffix(btn)
        else:
            row = Adw.SwitchRow(title=title)
            row.set_active(self.status.get(item["id"]) == "applied")
            row.connect("notify::active", self.on_toggle, item)
        help_btn = Gtk.MenuButton(icon_name="help-about-symbolic")
        help_btn.set_has_frame(False)
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        desc = Gtk.Label(label=loc(item.get("description")), wrap=True, xalign=0)
        cmd = Gtk.Label(label=item.get("apply", ""), wrap=True, xalign=0)
        cmd.add_css_class("monospace")
        risk = Gtk.Label(label=f"{item.get('risk')} · {item.get('requires_restart')}", xalign=0)
        box.append(desc)
        box.append(cmd)
        box.append(risk)
        if item.get("reversible"):
            undo = Gtk.Button(label=t("undo"))
            undo.connect("clicked", lambda *_: self.undo_id(item["id"]))
            box.append(undo)
        pop.set_child(box)
        help_btn.set_popover(pop)
        row.add_suffix(help_btn)
        if item["id"] in self.errors:
            err = Gtk.Label(label=self.errors[item["id"]])
            err.add_css_class("error")
            row.add_suffix(err)
            retry = Gtk.Button(label=t("retry"))
            retry.connect("clicked", lambda *_: self.apply_ids([item["id"]]))
            row.add_suffix(retry)
        elif self.status.get(item["id"]) == "applied":
            mark = Gtk.Label(label=t("applied"))
            mark.add_css_class("dim-label")
            row.add_suffix(mark)
        return row

    def on_toggle(self, row: Adw.SwitchRow, _pspec, item: dict) -> None:
        if row.get_active():
            self.apply_ids([item["id"]])
        elif item.get("reversible"):
            self.undo_id(item["id"])

    def apply_ids(self, ids: list[str]) -> None:
        catalog = {item["id"]: item for item in self.catalog}
        selected = [catalog[i] for i in ids if i in catalog]
        admin = [item for item in selected if item.get("requires_admin")]
        user = [item for item in selected if not item.get("requires_admin")]
        if not self.baseline_ready:
            capture_baseline([item["id"] for item in selected] or [self.catalog[0]["id"]])
            self.baseline_ready = True
        if admin:
            dialog = Adw.AlertDialog(
                heading=t("need_root").format(n=len(admin), m=len(selected)),
                body="Root-операции выполняет helper через pkexec. GUI остаётся в пользовательской сессии.",
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("user", "User only")
            dialog.add_response("all", t("apply"))
            dialog.set_response_appearance("all", Adw.ResponseAppearance.SUGGESTED)
            dialog.connect("response", self.on_admin_response, user, admin)
            dialog.present(self.win)
            return
        self.run_batch(user, admin=[])

    def on_admin_response(self, _dialog, response: str, user: list[dict], admin: list[dict]) -> None:
        if response == "cancel":
            return
        if response == "user":
            self.run_batch(user, admin=[])
            return
        self.run_batch(user, admin=admin)

    def run_batch(self, user: list[dict], admin: list[dict]) -> None:
        for item in user:
            result = apply_tweak(item["id"], "apply")
            if result.get("exitCode") != 0:
                self.errors[item["id"]] = result.get("stderr") or t("error")
            else:
                self.errors.pop(item["id"], None)
                self.status[item["id"]] = "applied"
        helper = Path(__file__).resolve().parent / "helper.py"
        pkexec = shutil.which("pkexec")
        for item in admin:
            if pkexec:
                proc = subprocess.run(
                    [pkexec, sys.executable, str(helper), item["id"], "apply", "linux"],
                    text=True,
                    capture_output=True,
                )
                try:
                    result = json.loads(proc.stdout or "{}")
                except json.JSONDecodeError as exc:
                    result = {"exitCode": 1, "stderr": str(exc)}
                    log_event({"tweakId": item["id"], "op": "apply", "exitCode": 1, "stderr": str(exc), "exceptionType": "JSONDecodeError"})
            else:
                result = {"exitCode": 1, "stderr": "pkexec is not installed"}
                log_event({"tweakId": item["id"], "op": "apply", "exitCode": 1, "stderr": "pkexec missing"})
            if result.get("exitCode") != 0:
                self.errors[item["id"]] = result.get("stderr") or t("error")
            else:
                self.errors.pop(item["id"], None)
                self.status[item["id"]] = "applied"
        self.rebuild()

    def undo_id(self, tweak_id: str) -> None:
        item = next(tweak for tweak in self.catalog if tweak["id"] == tweak_id)
        if item.get("requires_admin") and shutil.which("pkexec"):
            helper = Path(__file__).resolve().parent / "helper.py"
            proc = subprocess.run(
                [shutil.which("pkexec"), sys.executable, str(helper), tweak_id, "restore", "linux"],
                text=True,
                capture_output=True,
            )
            try:
                result = json.loads(proc.stdout or "{}")
            except json.JSONDecodeError as exc:
                result = {"exitCode": 1, "stderr": str(exc)}
        else:
            result = apply_tweak(tweak_id, "restore")
        if result.get("exitCode") != 0:
            self.errors[tweak_id] = result.get("stderr") or t("error")
        else:
            self.status[tweak_id] = "idle"
            self.errors.pop(tweak_id, None)
        self.rebuild()

    def presets_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("presets"))
        for preset_id in ("video", "gaming", "streaming", "audio", "dev", "privacy", "battery"):
            preset = self.presets[preset_id]
            ids = preset["tweaks"]["linux"]
            row = Adw.ActionRow(title=loc(preset["title"]), subtitle=f"{loc(preset['summary'])} · {len(ids)}")
            details = Gtk.Button(label=t("details"))
            details.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            apply_btn = Gtk.Button(label=t("apply"))
            apply_btn.connect("clicked", lambda *_, p=preset: self.show_preset(p))
            row.add_suffix(details)
            row.add_suffix(apply_btn)
            group.add(row)
        page.add(group)
        return page

    def show_preset(self, preset: dict) -> None:
        ids = preset["tweaks"]["linux"]
        commands = []
        catalog = {item["id"]: item for item in self.catalog}
        for tweak_id in ids:
            item = catalog.get(tweak_id)
            if item:
                commands.append(f"{tweak_id}: {item['apply']}")
        dialog = Adw.AlertDialog(heading=loc(preset["title"]), body="\n".join(commands[:40]))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("apply", t("apply"))
        dialog.connect("response", lambda _d, resp: self.apply_ids(ids) if resp == "apply" else None)
        dialog.present(self.win)

    def about_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("about"))
        group.add(Adw.ActionRow(title="SuperTweaker", subtitle=f"Version {VERSION}"))
        group.add(Adw.ActionRow(title=t("sysinfo"), subtitle=f"{platform.system()} {platform.release()} {platform.machine()}"))
        credits = Adw.PreferencesGroup(title="Credits")
        text = Gtk.Label(label=t("credits"), wrap=True, xalign=0)
        credits.add(text)
        link = Gtk.LinkButton(uri="https://github.com/MarkAdderly/MakuTweaker", label="MakuTweaker")
        credits.add(link)
        page.add(group)
        page.add(credits)
        return page

    def settings_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("settings"))
        lang = Adw.ComboRow(title=t("lang"))
        lang.set_model(Gtk.StringList.new(["ru", "en"]))
        theme = Adw.ComboRow(title=t("theme"))
        theme.set_model(Gtk.StringList.new(["system", "light", "dark"]))
        theme.connect("notify::selected", self.on_theme)
        group.add(lang)
        group.add(theme)
        page.add(group)
        return page

    def on_theme(self, row: Adw.ComboRow, _pspec) -> None:
        manager = Adw.StyleManager.get_default()
        choice = row.get_selected()
        if choice == 1:
            manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        elif choice == 2:
            manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        else:
            manager.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def backups_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=t("backups"))
        export_btn = Gtk.Button(label="Export .stpreset")
        export_btn.connect("clicked", self.on_export)
        import_btn = Gtk.Button(label="Import .stpreset")
        import_btn.connect("clicked", self.on_import)
        log_btn = Gtk.Button(label=t("export_log"))
        log_btn.connect("clicked", self.on_export_log)
        row = Adw.ActionRow(title="baseline.json", subtitle=str(DATA_DIR))
        row.add_suffix(export_btn)
        row.add_suffix(import_btn)
        row.add_suffix(log_btn)
        group.add(row)
        page.add(group)
        return page

    def on_export(self, *_args) -> None:
        path = DATA_DIR / "export.stpreset"
        selected = [tid for tid, state in self.status.items() if state == "applied"]
        export_preset(path, selected)
        log_event({"op": "export", "exitCode": 0, "stdout": str(path)})

    def on_import(self, *_args) -> None:
        path = DATA_DIR / "export.stpreset"
        if path.exists():
            ids = import_preset(path)
            self.apply_ids(ids)

    def on_export_log(self, *_args) -> None:
        src = DATA_DIR / "logs" / "execution.jsonl"
        dest = DATA_DIR / "diagnostic-log.jsonl"
        if src.exists():
            dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    def tools_page(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        info = Adw.PreferencesGroup(title=t("sysinfo"))
        info.add(Adw.ActionRow(title=platform.platform(), subtitle=platform.machine()))
        procs = Adw.PreferencesGroup(title=t("procs"))
        try:
            output = subprocess.check_output(["ps", "-eo", "pid,comm", "--sort=-pid"], text=True, timeout=5)
        except (subprocess.SubprocessError, OSError) as exc:
            output = str(exc)
            log_event({"op": "ps", "exitCode": 1, "stderr": str(exc), "exceptionType": type(exc).__name__})
        for line in output.splitlines()[1:16]:
            procs.add(Adw.ActionRow(title=line.strip()))
        services = Adw.PreferencesGroup(title=t("services"))
        try:
            output = subprocess.check_output(
                ["systemctl", "list-units", "--type=service", "--no-pager", "--no-legend"],
                text=True,
                timeout=8,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            output = str(exc)
            log_event({"op": "systemctl", "exitCode": 1, "stderr": str(exc), "exceptionType": type(exc).__name__})
        for line in output.splitlines()[:16]:
            services.add(Adw.ActionRow(title=line.strip()[:80]))
        page.add(info)
        page.add(procs)
        page.add(services)
        return page


def main() -> int:
    if os.geteuid() == 0:
        sys.stderr.write(t("root_refuse") + "\n")
        return 1
    Adw.init()
    app = SuperTweakerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
