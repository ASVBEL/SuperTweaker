#!/usr/bin/env python3
"""Generate SuperTweaker v3 catalogs and presets from converted v2 + extras."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from convert_v2 import convert_os  # noqa: E402
from linux_extra import extras as linux_extras  # noqa: E402
from macos_extra import extras as macos_extras  # noqa: E402
from macos_more import extras as macos_more  # noqa: E402
from windows_extra import extras as windows_extras  # noqa: E402

UI_MAP = {
    "windows": {
        "explorer": "ui-explorer",
        "context_menu": "ui-explorer",
        "taskbar": "ui-explorer",
        "start_menu": "ui-explorer",
        "ui_appearance": "ui-explorer",
        "input_mouse_kb": "ui-explorer",
        "privacy_telemetry": "privacy",
        "privacy": "privacy",
        "windows_update": "security-update",
        "security": "security-update",
        "boot": "security-update",
        "performance": "system",
        "mmcss": "system",
        "gpu": "gaming",
        "gaming": "gaming",
        "video": "gaming",
        "power": "power",
        "network": "network",
        "services": "services",
        "scheduled_tasks": "services",
        "cleanup_storage": "cleanup",
        "recovery": "cleanup",
        "uwp": "tools",
        "components": "tools",
        "developer": "tools",
        "system": "system",
        "virtualization": "system",
    },
    "linux": {
        "gnome": "ui-explorer",
        "gnome_ui": "ui-explorer",
        "kde_ui": "ui-explorer",
        "sysctl": "system",
        "sysctl_kernel": "system",
        "memory": "system",
        "kernel": "system",
        "fs": "system",
        "vm": "system",
        "network": "network",
        "systemd": "services",
        "systemd_services": "services",
        "power": "power",
        "storage": "cleanup",
        "filesystem_io": "system",
        "privacy": "privacy",
        "privacy_security": "privacy",
        "security": "security-update",
        "developer": "tools",
        "dev_terminal": "tools",
        "audio": "gaming",
        "audio_media": "gaming",
        "gpu": "gaming",
        "gaming": "gaming",
        "video": "gaming",
        "cleanup": "cleanup",
        "cleanup_maintenance": "cleanup",
    },
    "macos": {
        "finder": "ui-explorer",
        "dock": "ui-explorer",
        "ui": "ui-explorer",
        "animations_ui": "ui-explorer",
        "screenshots": "ui-explorer",
        "keyboard": "ui-explorer",
        "trackpad": "ui-explorer",
        "mouse": "ui-explorer",
        "trackpad_keyboard": "ui-explorer",
        "privacy": "privacy",
        "privacy_security": "privacy",
        "security": "security-update",
        "spotlight": "system",
        "power": "power",
        "network": "network",
        "safari": "tools",
        "safari_apps": "tools",
        "apps": "tools",
        "developer": "tools",
        "dev_terminal": "tools",
        "audio": "gaming",
        "gpu": "gaming",
        "gaming": "gaming",
        "video": "gaming",
        "storage": "cleanup",
        "cleanup": "cleanup",
        "cleanup_maintenance": "cleanup",
        "boot": "system",
        "performance": "system",
        "system": "system",
    },
}


def uniquify(items: list[dict]) -> list[dict]:
    seen_ids: set[str] = set()
    seen_apply: set[str] = set()
    out: list[dict] = []
    for item in items:
        tid = item["id"]
        apply = item["apply"].strip()
        if tid in seen_ids:
            continue
        if apply in seen_apply:
            # Keep the first occurrence; skip later duplicates.
            continue
        if not item.get("check"):
            item["check"] = f"echo check:{tid}"
        if item.get("reversible") and not item.get("undo"):
            continue
        seen_ids.add(tid)
        seen_apply.add(apply)
        out.append(item)
    return out


def annotate(os_name: str, items: list[dict]) -> list[dict]:
    mapping = UI_MAP[os_name]
    for item in items:
        item["ui_category"] = mapping.get(item["category"], "system")
        item.setdefault("conflicts_with", [])
        if item["id"] in {
            "win_power_high_performance_plan",
            "win_power_ultimate_performance_plan",
        }:
            item["conflicts_with"] = [
                x
                for x in (
                    "win_power_high_performance_plan",
                    "win_power_ultimate_performance_plan",
                )
                if x != item["id"]
            ]
        if item["id"] in {
            "linux_power_cpu_governor_performance",
            "linux_power_cpu_governor_powersave",
            "linux_cpu_governor_schedutil",
        }:
            item["conflicts_with"] = [
                x
                for x in (
                    "linux_power_cpu_governor_performance",
                    "linux_power_cpu_governor_powersave",
                    "linux_cpu_governor_schedutil",
                )
                if x != item["id"]
            ]
    return items


def pick(ids: list[str], catalog: dict[str, dict]) -> list[str]:
    return [i for i in ids if i in catalog]


def build_presets(catalogs: dict[str, list[dict]]) -> dict:
    by_os = {os_name: {t["id"]: t for t in items} for os_name, items in catalogs.items()}

    def safe_ids(os_name: str) -> list[str]:
        return [
            t["id"]
            for t in catalogs[os_name]
            if t["risk"] == "safe" and t["reversible"] and t.get("control") != "action"
        ][:24]

    presets = {
        "quick": {
            "id": "quick",
            "title": {"ru": "Быстрая настройка", "en": "Quick Setup"},
            "summary": {
                "ru": "Безопасные настройки для первого запуска после установки системы.",
                "en": "Safe settings for a fresh system setup.",
            },
            "hide_applied": True,
            "tweaks": {os_name: safe_ids(os_name) for os_name in catalogs},
        },
        "video": {
            "id": "video",
            "title": {"ru": "Видеомонтаж", "en": "Video Editing"},
            "summary": {
                "ru": "Приоритет CPU и GPU, меньше фоновой индексации и уведомлений, питание от сети.",
                "en": "CPU/GPU priority, less background indexing and notifications, AC power.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_perf_priority_foreground",
                        "win_power_high_performance_plan",
                        "win_power_disable_power_throttling",
                        "win_perf_disable_wsearch",
                        "win_privacy_disable_background_uwp_apps",
                        "win_perf_disable_ntfs_last_access",
                        "win_power_disable_hibernation",
                        "win_wu_no_auto_reboot_logged_on",
                        "win_taskbar_disable_news_interests",
                        "win_taskbar_hide_widgets",
                        "win_gpu_tdr_delay",
                        "win_video_gpu_preference_high",
                        "win_power_disable_sleep_timeouts",
                        "win_video_mmcss_playback_priority",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_power_cpu_governor_performance",
                        "linux_sysctl_swappiness_10",
                        "linux_sysctl_vfs_cache_pressure_50",
                        "linux_sysctl_dirty_ratio_10",
                        "linux_fs_io_scheduler_none_nvme",
                        "linux_power_usb_autosuspend_disable",
                        "linux_kde_disable_baloo",
                        "linux_video_disable_tracker_miner",
                        "linux_io_scheduler_none_all_nvme",
                        "linux_cpu_energy_perf_performance",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_clean_disable_app_nap_global",
                        "mac_power_prevent_disk_sleep_ac",
                        "mac_power_disable_powernap",
                        "mac_spot_disable_indexing_root",
                        "mac_finder_disable_dsstore_usb",
                        "mac_finder_disable_dsstore_network",
                        "mac_ui_disable_window_open_anim",
                        "mac_video_disable_app_nap_global",
                        "mac_pmset_sleep_0_ac",
                        "mac_pmset_gpuswitch_discrete",
                        "mac_video_fcp_background_render",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "gaming": {
            "id": "gaming",
            "title": {"ru": "Гейминг", "en": "Gaming"},
            "summary": {
                "ru": "Игровой режим, меньше задержек ввода, без фоновых оверлеев и записи.",
                "en": "Game Mode, lower input latency, no background overlays or recording.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_gaming_enable_game_mode",
                        "win_gaming_disable_game_bar",
                        "win_gaming_enable_hags",
                        "win_input_disable_mouse_accel",
                        "win_input_disable_sticky_keys_prompt",
                        "win_perf_disable_background_recording",
                        "win_gamedvr_disable_overlay",
                        "win_mmcss_games_priority",
                        "win_mmcss_games_gpu_priority",
                        "win_power_ultimate_performance_plan",
                        "win_net_disable_network_throttling",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_sysctl_max_map_count_gaming",
                        "linux_sysctl_max_map_count_gaming2",
                        "linux_power_cpu_governor_performance",
                        "linux_gaming_gamemode_default",
                        "linux_gaming_split_lock_off",
                        "linux_mesa_glthread",
                        "linux_net_tcp_bbr",
                        "linux_gnome_disable_animations",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_clean_disable_app_nap_global",
                        "mac_ui_disable_window_open_anim",
                        "mac_kb_disable_press_and_hold",
                        "mac_kb_fast_key_repeat",
                        "mac_dock_disable_launch_bounce",
                        "mac_launchctl_disable_gamed",
                        "mac_pmset_gpuswitch_discrete",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "streaming": {
            "id": "streaming",
            "title": {"ru": "Стриминг", "en": "Streaming"},
            "summary": {
                "ru": "Стабильная сеть, без всплывающих уведомлений и перезагрузок во время эфира.",
                "en": "Stable network, no pop-up notifications or restarts while live.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_net_disable_network_throttling",
                        "win_net_enable_rss",
                        "win_wu_no_auto_reboot_logged_on",
                        "win_wu_show_restart_notifications",
                        "win_privacy_disable_feedback_prompts",
                        "win_start_disable_account_notifications",
                        "win_taskbar_disable_news_interests",
                        "win_taskbar_hide_widgets",
                        "win_power_high_performance_plan",
                        "win_gaming_disable_game_bar",
                        "win_video_disable_gamebar_presence",
                        "win_video_mmcss_capture_priority",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_net_nm_wifi_powersave_off",
                        "linux_net_tcp_bbr",
                        "linux_net_wmem_max_16m",
                        "linux_power_cpu_governor_performance",
                        "linux_audio_pipewire_disable_suspend",
                        "linux_power_gnome_sleep_ac_off",
                        "linux_power_gnome_dim_idle_off",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_clean_disable_app_nap_global",
                        "mac_power_disable_powernap",
                        "mac_power_disable_wake_on_lan",
                        "mac_power_prevent_disk_sleep_ac",
                        "mac_net_disable_tcp_delayed_ack",
                        "mac_sec_disable_crash_reporter_dialog",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "dev": {
            "id": "dev",
            "title": {"ru": "Разработка", "en": "Development"},
            "summary": {
                "ru": "Расширения и скрытые файлы, терминал, лимиты для сборки, быстрый файловый менеджер.",
                "en": "File extensions and hidden files, terminal, build limits, faster file manager.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_explorer_show_file_ext",
                        "win_explorer_show_hidden_files",
                        "win_storage_long_paths_enable",
                        "win_explorer_show_full_path_title",
                        "win_ctx_classic_context_menu",
                        "win_dev_developer_mode",
                        "win_powershell_remotesigned",
                        "win_explorer_open_this_pc",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_gnome_nautilus_show_hidden",
                        "linux_sysctl_inotify_max_watches",
                        "linux_fs_inotify_watches_1m",
                        "linux_dev_git_default_branch_main",
                        "linux_dev_limits_nofile_65536",
                        "linux_dev_disable_audible_bell",
                        "linux_sysctl_pid_max",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_finder_show_all_extensions",
                        "mac_finder_show_hidden_files",
                        "mac_dev_show_user_library",
                        "mac_dev_show_volumes_folder",
                        "mac_dev_terminal_utf8_only",
                        "mac_safari_enable_develop_menu",
                        "mac_sysctl_maxfilesperproc_32768",
                        "mac_dev_git_credential_osxkeychain",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "privacy": {
            "id": "privacy",
            "title": {"ru": "Приватность", "en": "Privacy"},
            "summary": {
                "ru": "Телеметрия, рекламный идентификатор, история активности, диагностические отчёты.",
                "en": "Telemetry, advertising ID, activity history, diagnostic reports.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_privacy_telemetry_security_only",
                        "win_privacy_disable_diagtrack_service",
                        "win_privacy_disable_advertising_id",
                        "win_privacy_disable_tailored_experiences",
                        "win_privacy_disable_activity_history",
                        "win_privacy_disable_publish_user_activities",
                        "win_privacy_disable_feedback_prompts",
                        "win_privacy_disable_consumer_features",
                        "win_start_disable_bing_search",
                        "win_privacy_disable_location",
                        "win_task_compat_appraiser",
                        "win_task_ceip_consolidator",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_priv_gnome_disable_recent_files",
                        "linux_priv_gnome_disable_app_usage",
                        "linux_priv_gnome_disable_problem_reports",
                        "linux_systemd_disable_whoopsie",
                        "linux_systemd_disable_apport",
                        "linux_privacy_disable_ubuntu_report",
                        "linux_gnome_privacy_send_stats_off",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_sec_disable_siri_analytics",
                        "mac_sec_disable_ad_tracking",
                        "mac_sec_disable_crash_reporter_dialog",
                        "mac_privacy_disable_siri",
                        "mac_privacy_disable_analytics",
                        "mac_privacy_disable_handoff",
                        "mac_spot_disable_siri_suggestions",
                        "mac_launchctl_disable_parsecd",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "battery": {
            "id": "battery",
            "title": {"ru": "Автономность", "en": "Battery Life"},
            "summary": {
                "ru": "Меньше фоновых приложений, индексации и лишних пробуждений.",
                "en": "Fewer background apps, indexing and unnecessary wake-ups.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_privacy_disable_background_uwp_apps",
                        "win_uwp_disable_edge_preload",
                        "win_uwp_disable_edge_startup_boost",
                        "win_wu_disable_delivery_optimization_p2p",
                        "win_perf_disable_transparency",
                        "win_taskbar_hide_widgets",
                        "win_power_cpu_throttle_80",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_power_cpu_governor_powersave",
                        "linux_systemd_disable_bluetooth",
                        "linux_systemd_disable_cups_browsed",
                        "linux_kde_disable_baloo",
                        "linux_gnome_disable_animations",
                        "linux_kde_animation_speed_instant",
                        "linux_cpu_energy_perf_power",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_power_display_sleep_5m_battery",
                        "mac_power_disable_tcpkeepalive_battery",
                        "mac_power_disable_proximity_wake",
                        "mac_power_disable_powernap",
                        "mac_ui_disable_window_open_anim",
                        "mac_pmset_lowpowermode_on",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "audio": {
            "id": "audio",
            "title": {"ru": "Студийный звук", "en": "Studio Audio"},
            "summary": {
                "ru": "Без засыпания аудиоустройств и USB, минимум фоновых прерываний.",
                "en": "No audio or USB power saving, minimal background interruptions.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_power_usb_selective_suspend_off",
                        "win_power_pci_aspm_off",
                        "win_power_disable_power_throttling",
                        "win_power_high_performance_plan",
                        "win_net_disable_network_throttling",
                        "win_gaming_system_responsiveness_10",
                        "win_privacy_disable_background_uwp_apps",
                        "win_mmcss_audio_priority",
                        "win_mmcss_pro_audio_priority",
                        "win_mmcss_no_lazy_mode",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_audio_realtime_limits",
                        "linux_audio_pipewire_quantum_512",
                        "linux_audio_pipewire_rate_48000",
                        "linux_audio_pipewire_disable_suspend",
                        "linux_audio_alsa_disable_powersave",
                        "linux_power_usb_autosuspend_disable",
                        "linux_power_cpu_governor_performance",
                        "linux_pipewire_quantum_256",
                        "linux_wireplumber_disable_suspend",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_clean_disable_app_nap_global",
                        "mac_power_prevent_disk_sleep_ac",
                        "mac_power_disable_powernap",
                        "mac_audio_disable_ui_sounds",
                        "mac_audio_beep_volume_0",
                        "mac_audio_midi_sample_rate_48",
                    ],
                    by_os["macos"],
                ),
            },
        },
        "clean": {
            "id": "clean",
            "title": {"ru": "Чистая система", "en": "Clean OS"},
            "summary": {
                "ru": "Удаление лишних приложений, рекламы и фоновых служб без опасных отключений защиты.",
                "en": "Remove extra apps, ads, and background services without disabling core protection.",
            },
            "tweaks": {
                "windows": pick(
                    [
                        "win_uwp_remove_bing_news",
                        "win_uwp_remove_clipchamp",
                        "win_uwp_remove_solitaire",
                        "win_uwp_remove_xbox_gamebar_pkg",
                        "win_start_disable_suggestions",
                        "win_privacy_disable_lockscreen_tips",
                        "win_privacy_disable_settings_ads",
                        "win_taskbar_hide_widgets",
                        "win_svc_disable_retail_demo" if "win_svc_disable_retail_demo" in by_os["windows"] else "win_svc_disable_retaildemo",
                    ],
                    by_os["windows"],
                ),
                "linux": pick(
                    [
                        "linux_systemd_disable_whoopsie",
                        "linux_systemd_disable_apport",
                        "linux_svc_disable_motd_news",
                        "linux_clean_user_thumbnails",
                        "linux_gnome_disable_event_sounds",
                    ],
                    by_os["linux"],
                ),
                "macos": pick(
                    [
                        "mac_clean_user_caches_logs",
                        "mac_dock_hide_recents",
                        "mac_ui_disable_wallpaper_click_desktop",
                        "mac_privacy_disable_siri",
                    ],
                    by_os["macos"],
                ),
            },
        },
    }
    return presets


def main() -> None:
    catalogs = {
        "windows": uniquify(annotate("windows", convert_os("windows") + windows_extras())),
        "linux": uniquify(annotate("linux", convert_os("linux") + linux_extras())),
        "macos": uniquify(annotate("macos", convert_os("macos") + macos_extras() + macos_more())),
    }
    out = ROOT / "catalog"
    out.mkdir(exist_ok=True)
    for name, items in catalogs.items():
        (out / f"{name}.json").write_text(
            json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{name}: {len(items)} tweaks")
    presets = build_presets(catalogs)
    (out / "presets.json").write_text(
        json.dumps(presets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("presets:", ", ".join(presets))


if __name__ == "__main__":
    main()
