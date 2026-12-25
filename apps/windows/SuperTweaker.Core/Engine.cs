using System.Diagnostics;
using System.Security.Principal;
using System.Text;
using System.Text.Json;

namespace SuperTweaker.Core;

public sealed class Engine
{
    public const string HostsStart = "# >>> SuperTweaker v3 START";
    public const string HostsEnd = "# <<< SuperTweaker v3 END";

    public static readonly string[] CriticalPackages =
    {
        "Microsoft.WindowsStore",
        "Microsoft.VCLibs",
        "Microsoft.UI.Xaml",
        "Microsoft.NET.Native",
        "Microsoft.DesktopAppInstaller",
        "Microsoft.SecHealthUI",
        "Microsoft.WindowsTerminal",
        "Microsoft.AAD.BrokerPlugin",
        "Microsoft.AccountsControl",
    };

    private readonly string _catalogDir;
    private readonly string _dataDir;
    private readonly Dictionary<string, Tweak> _tweaks;

    public Engine(string catalogDir, string? dataDir = null)
    {
        _catalogDir = catalogDir;
        _dataDir = dataDir ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "SuperTweaker");
        Directory.CreateDirectory(_dataDir);
        Directory.CreateDirectory(Path.Combine(_dataDir, "logs"));
        var json = File.ReadAllText(Path.Combine(_catalogDir, "windows.json"));
        var list = JsonSerializer.Deserialize<List<Tweak>>(json) ?? new List<Tweak>();
        _tweaks = list.ToDictionary(t => t.Id, StringComparer.Ordinal);
    }

    public IReadOnlyDictionary<string, Tweak> Tweaks => _tweaks;

    public Dictionary<string, Preset> LoadPresets()
    {
        var json = File.ReadAllText(Path.Combine(_catalogDir, "presets.json"));
        return JsonSerializer.Deserialize<Dictionary<string, Preset>>(json) ?? new();
    }

    public bool IsAdministrator()
    {
        if (!OperatingSystem.IsWindows())
        {
            return false;
        }
        using var identity = WindowsIdentity.GetCurrent();
        return new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator);
    }

    public void EnsureBaseline(IEnumerable<string> tweakIds)
    {
        var path = Path.Combine(_dataDir, "baseline.json");
        if (File.Exists(path))
        {
            return;
        }
        var snapshot = new Dictionary<string, object?>
        {
            ["created"] = DateTimeOffset.Now.ToString("o"),
            ["protected"] = true,
            ["tweaks"] = new Dictionary<string, object?>(),
        };
        var tweaks = (Dictionary<string, object?>)snapshot["tweaks"]!;
        foreach (var id in tweakIds)
        {
            if (!_tweaks.TryGetValue(id, out var tweak))
            {
                continue;
            }
            var result = RunShell(tweak.Check);
            tweaks[id] = new Dictionary<string, object?>
            {
                ["existed"] = result.ExitCode == 0,
                ["stdout"] = result.Stdout,
                ["check"] = tweak.Check,
            };
        }
        WriteAtomic(path, JsonSerializer.Serialize(snapshot, new JsonSerializerOptions { WriteIndented = true }));
        Log(new CommandResult { Op = "baseline", ExitCode = 0, Stdout = path });
        TryCreateRestorePoint();
    }

    public CommandResult Apply(string tweakId, string op, bool dryRun = false)
    {
        if (!_tweaks.TryGetValue(tweakId, out var tweak))
        {
            var missing = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 2, Stderr = "unknown tweak id" };
            Log(missing);
            return missing;
        }
        if (IsDeniedPackage(tweak))
        {
            var denied = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 4, Stderr = "package is on the critical deny-list" };
            Log(denied);
            return denied;
        }
        if (op != "status")
        {
            EnsureBaseline(new[] { tweakId });
        }
        try
        {
            var command = Resolve(tweak, op);
            if (dryRun)
            {
                var preview = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 0, Stdout = command };
                Log(preview);
                return preview;
            }
            CommandResult result;
            if (command == "__hosts_apply__")
            {
                result = HostsApply();
            }
            else if (command == "__hosts_undo__")
            {
                result = HostsUndo();
            }
            else
            {
                result = RunShell(command);
            }
            result.TweakId = tweakId;
            result.Op = op;
            if (op == "apply" && result.ExitCode == 0 && !string.IsNullOrEmpty(tweak.CheckApplied))
            {
                var verify = RunShell(tweak.Check);
                if (!verify.Stdout.Contains(tweak.CheckApplied, StringComparison.OrdinalIgnoreCase))
                {
                    result.ExitCode = 3;
                    result.Stderr += " state did not match expected value";
                }
            }
            Log(result);
            return result;
        }
        catch (Exception ex)
        {
            var fail = new CommandResult
            {
                TweakId = tweakId,
                Op = op,
                ExitCode = 1,
                Stderr = ex.Message,
                ExceptionType = ex.GetType().Name,
            };
            Log(fail);
            return fail;
        }
    }

    private string Resolve(Tweak tweak, string op)
    {
        if (op == "status")
        {
            return tweak.Check;
        }
        var command = op == "restore" ? tweak.Undo : tweak.Apply;
        if (command == "supertweaker-hosts-apply")
        {
            return "__hosts_apply__";
        }
        if (command == "supertweaker-hosts-undo")
        {
            return "__hosts_undo__";
        }
        if (command == "supertweaker-baseline-restore")
        {
            return RestoreFromBaseline(tweak);
        }
        return command;
    }

    private string RestoreFromBaseline(Tweak tweak)
    {
        var path = Path.Combine(_dataDir, "baseline.json");
        if (!File.Exists(path))
        {
            throw new InvalidOperationException("baseline missing");
        }
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        if (!doc.RootElement.GetProperty("tweaks").TryGetProperty(tweak.Id, out var saved))
        {
            throw new InvalidOperationException("baseline entry missing");
        }
        var stdout = saved.GetProperty("stdout").GetString() ?? "";
        if (tweak.Id == "win_perf_disable_ntfs_last_access")
        {
            var value = ParseFsutil(stdout, fallback: 2);
            return $"fsutil behavior set disablelastaccess {value}";
        }
        if (tweak.Id == "win_perf_disable_8dot3_names")
        {
            var value = ParseFsutil(stdout, fallback: 2);
            return $"fsutil behavior set disable8dot3 {value}";
        }
        if (tweak.Id is "win_power_usb_selective_suspend_off" or "win_power_pci_aspm_off")
        {
            return tweak.Apply.Replace(" 0 &&", " 1 &&");
        }
        return tweak.Undo == "supertweaker-baseline-restore" ? tweak.Check : tweak.Undo;
    }

    private static int ParseFsutil(string stdout, int fallback)
    {
        foreach (var token in stdout.Split(new[] { ' ', '\t', '\r', '\n', '=', ':' }, StringSplitOptions.RemoveEmptyEntries))
        {
            if (int.TryParse(token, out var value) && value is >= 0 and <= 3)
            {
                return value;
            }
        }
        return fallback;
    }

    private bool IsDeniedPackage(Tweak tweak)
    {
        if (!tweak.Apply.Contains("Remove-Appx", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        return CriticalPackages.Any(p => tweak.Apply.Contains(p, StringComparison.OrdinalIgnoreCase));
    }

    public CommandResult HostsApply()
    {
        return EditHosts(add: true);
    }

    public CommandResult HostsUndo()
    {
        return EditHosts(add: false);
    }

    private CommandResult EditHosts(bool add)
    {
        var hosts = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "drivers", "etc", "hosts");
        if (!OperatingSystem.IsWindows())
        {
            hosts = Environment.GetEnvironmentVariable("SUPERTWEAKER_HOSTS") ?? hosts;
        }
        var original = File.Exists(hosts) ? File.ReadAllText(hosts) : "";
        var newline = original.Contains("\r\n") ? "\r\n" : "\n";
        var lines = original.Replace("\r\n", "\n").Split('\n').ToList();
        if (lines.Count > 0 && lines[^1] == "")
        {
            lines.RemoveAt(lines.Count - 1);
        }
        var starts = lines.Select((line, i) => (line, i)).Where(x => x.line.Trim() == HostsStart).Select(x => x.i).ToList();
        var ends = lines.Select((line, i) => (line, i)).Where(x => x.line.Trim() == HostsEnd).Select(x => x.i).ToList();
        if (starts.Count > 1 || ends.Count > 1 || (starts.Count == 1) != (ends.Count == 1) || (starts.Count == 1 && starts[0] >= ends[0]))
        {
            return new CommandResult { ExitCode = 1, Stderr = "hosts markers are damaged or duplicated" };
        }
        if (starts.Count == 1)
        {
            lines.RemoveRange(starts[0], ends[0] - starts[0] + 1);
        }
        if (add)
        {
            lines.Add(HostsStart);
            lines.Add("0.0.0.0 vortex.data.microsoft.com");
            lines.Add("0.0.0.0 settings-win.data.microsoft.com");
            lines.Add(HostsEnd);
        }
        var backup = hosts + $".supertweaker-{DateTime.Now:yyyyMMddHHmmss}.bak";
        if (File.Exists(hosts))
        {
            File.Copy(hosts, backup, overwrite: false);
        }
        var tmp = hosts + ".supertweaker.tmp";
        File.WriteAllText(tmp, string.Join(newline, lines) + newline, new UTF8Encoding(false));
        File.Copy(tmp, hosts, overwrite: true);
        File.Delete(tmp);
        RunShell("ipconfig /flushdns");
        return new CommandResult { ExitCode = 0, Stdout = add ? "hosts block applied" : "hosts block removed" };
    }

    private void TryCreateRestorePoint()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }
        var result = RunShell("powershell -NoProfile -Command \"Checkpoint-Computer -Description 'SuperTweaker v3 before changes' -RestorePointType MODIFY_SETTINGS\"");
        Log(result);
    }

    public CommandResult RunShell(string command)
    {
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = OperatingSystem.IsWindows() ? "cmd.exe" : "/bin/bash",
                Arguments = OperatingSystem.IsWindows() ? "/c " + command : "-lc " + Quote(command),
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            using var proc = Process.Start(psi) ?? throw new InvalidOperationException("process failed to start");
            var stdout = proc.StandardOutput.ReadToEnd();
            var stderr = proc.StandardError.ReadToEnd();
            proc.WaitForExit(60000);
            return new CommandResult
            {
                ExitCode = proc.HasExited ? proc.ExitCode : 124,
                Stdout = stdout,
                Stderr = proc.HasExited ? stderr : "timeout",
            };
        }
        catch (Exception ex)
        {
            return new CommandResult { ExitCode = 1, Stderr = ex.Message, ExceptionType = ex.GetType().Name };
        }
    }

    private void Log(CommandResult result)
    {
        var path = Path.Combine(_dataDir, "logs", "execution.jsonl");
        File.AppendAllText(path, JsonSerializer.Serialize(result) + Environment.NewLine);
    }

    private static void WriteAtomic(string path, string contents)
    {
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, contents);
        File.Copy(tmp, path, overwrite: true);
        File.Delete(tmp);
    }

    private static string Quote(string command) => "'" + command.Replace("'", "'\"'\"'") + "'";
}
