using System.Diagnostics;
using System.IO;
using System.Windows;
using SuperTweaker.Core;

namespace SuperTweaker;

public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        if (e.Args.Length >= 3 && e.Args[0] == "--helper")
        {
            var catalog = FindCatalog();
            var engine = new Engine(catalog);
            var result = engine.Apply(e.Args[1], e.Args[2]);
            Shutdown(result.ExitCode == 0 ? 0 : 1);
            return;
        }
        base.OnStartup(e);
    }

    public static string FindCatalog()
    {
        var local = Path.Combine(AppContext.BaseDirectory, "catalog");
        if (File.Exists(Path.Combine(local, "windows.json")))
        {
            return local;
        }
        var repo = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "catalog"));
        return repo;
    }

    public static void ElevateHelper(string tweakId, string op)
    {
        var exe = Environment.ProcessPath ?? Process.GetCurrentProcess().MainModule?.FileName
            ?? throw new InvalidOperationException("process path missing");
        var psi = new ProcessStartInfo
        {
            FileName = exe,
            Arguments = $"--helper {tweakId} {op}",
            UseShellExecute = true,
            Verb = "runas",
        };
        using var proc = Process.Start(psi);
        proc?.WaitForExit();
    }
}
