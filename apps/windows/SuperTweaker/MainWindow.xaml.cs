using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using SuperTweaker.Core;

namespace SuperTweaker;

public partial class MainWindow : MicaWPF.Controls.MicaWindow
{
    private readonly Engine _engine;
    private readonly Dictionary<string, Preset> _presets;
    private string _lang = "ru";
    private string _page = "quick";
    private string _query = "";

    public MainWindow()
    {
        InitializeComponent();
        _engine = new Engine(App.FindCatalog());
        _presets = _engine.LoadPresets();
        foreach (var item in new[]
                 {
                     "quick", "presets", "system", "privacy", "ui-explorer", "network", "gaming",
                     "services", "power", "cleanup", "security-update", "tools", "tools-page",
                     "backups", "settings", "about"
                 })
        {
            NavList.Items.Add(item);
        }
        NavList.SelectedIndex = 0;
        Title = _engine.IsAdministrator()
            ? "SuperTweaker — администратор"
            : "SuperTweaker";
    }

    private void NavList_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (NavList.SelectedItem is string page)
        {
            _page = page;
            Render();
        }
    }

    private void SearchBox_TextChanged(object sender, TextChangedEventArgs e)
    {
        _query = SearchBox.Text.Trim();
        Render();
    }

    private void Render()
    {
        ContentPanel.Children.Clear();
        if (_page == "about")
        {
            RenderAbout();
            return;
        }
        if (_page == "presets")
        {
            RenderPresets();
            return;
        }
        if (_page == "tools-page")
        {
            RenderTools();
            return;
        }
        IEnumerable<Tweak> items = _engine.Tweaks.Values;
        if (!string.IsNullOrEmpty(_query))
        {
            items = items.Where(Matches);
        }
        else if (_page == "quick" && _presets.TryGetValue("quick", out var quick))
        {
            var ids = quick.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            items = items.Where(t => ids.Contains(t.Id));
        }
        else if (_page is not ("backups" or "settings"))
        {
            items = items.Where(t => t.UiCategory == _page);
        }
        foreach (var tweak in items)
        {
            ContentPanel.Children.Add(BuildRow(tweak));
        }
    }

    private bool Matches(Tweak tweak)
    {
        var blob = $"{tweak.Id} {tweak.Title.For(_lang)} {tweak.Description.For(_lang)} {tweak.Apply} {string.Join(' ', tweak.Tags)}";
        return blob.Contains(_query, StringComparison.OrdinalIgnoreCase);
    }

    private UIElement BuildRow(Tweak tweak)
    {
        var grid = new Grid { Margin = new Thickness(0, 0, 0, 4), MinHeight = 40 };
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var title = new TextBlock { Text = tweak.Title.For(_lang), VerticalAlignment = VerticalAlignment.Center, FontSize = 14 };
        Grid.SetColumn(title, 0);
        grid.Children.Add(title);
        FrameworkElement control;
        if (tweak.ControlType == "info")
        {
            control = new TextBlock { Text = _lang == "ru" ? "Справка" : "Info", VerticalAlignment = VerticalAlignment.Center };
        }
        else if (tweak.ControlType == "action" || !tweak.Reversible)
        {
            var btn = new Button { Content = _lang == "ru" ? "Выполнить" : "Run", MinWidth = 88 };
            btn.Click += (_, _) => ApplyTweak(tweak);
            control = btn;
        }
        else
        {
            var toggle = new CheckBox { VerticalAlignment = VerticalAlignment.Center };
            toggle.Checked += (_, _) => ApplyTweak(tweak);
            toggle.Unchecked += (_, _) => UndoTweak(tweak);
            control = toggle;
        }
        Grid.SetColumn(control, 1);
        grid.Children.Add(control);
        var help = new Button { Content = "?", Width = 24, Height = 24, Margin = new Thickness(8, 0, 0, 0) };
        help.Click += (_, _) => MessageBox.Show(
            tweak.Description.For(_lang) + "\n\n" + tweak.Apply + "\n" + tweak.Risk,
            tweak.Title.For(_lang));
        Grid.SetColumn(help, 2);
        grid.Children.Add(help);
        return grid;
    }

    private void ApplyTweak(Tweak tweak)
    {
        _engine.EnsureBaseline(new[] { tweak.Id });
        CommandResult result;
        if (tweak.RequiresAdmin && !_engine.IsAdministrator())
        {
            try
            {
                App.ElevateHelper(tweak.Id, "apply");
                result = new CommandResult { ExitCode = 0 };
            }
            catch (Exception ex)
            {
                result = new CommandResult { ExitCode = 1, Stderr = ex.Message, ExceptionType = ex.GetType().Name };
            }
        }
        else
        {
            result = _engine.Apply(tweak.Id, "apply");
        }
        if (result.ExitCode != 0)
        {
            MessageBox.Show(result.Stderr, _lang == "ru" ? "Ошибка" : "Error");
        }
    }

    private void UndoTweak(Tweak tweak)
    {
        if (!tweak.Reversible)
        {
            return;
        }
        if (tweak.RequiresAdmin && !_engine.IsAdministrator())
        {
            App.ElevateHelper(tweak.Id, "restore");
            return;
        }
        var result = _engine.Apply(tweak.Id, "restore");
        if (result.ExitCode != 0)
        {
            MessageBox.Show(result.Stderr, _lang == "ru" ? "Ошибка" : "Error");
        }
    }

    private void RenderPresets()
    {
        foreach (var id in new[] { "video", "gaming", "streaming", "audio", "dev", "privacy", "battery" })
        {
            if (!_presets.TryGetValue(id, out var preset))
            {
                continue;
            }
            var ids = preset.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            var panel = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
            panel.Children.Add(new TextBlock { Text = preset.Title.For(_lang), FontSize = 14, FontWeight = FontWeights.SemiBold });
            panel.Children.Add(new TextBlock { Text = $"{preset.Summary.For(_lang)} · {ids.Count}", FontSize = 12 });
            var apply = new Button { Content = _lang == "ru" ? "Применить" : "Apply", HorizontalAlignment = HorizontalAlignment.Left };
            apply.Click += (_, _) =>
            {
                var preview = string.Join("\n", ids.Select(tid => _engine.Tweaks.TryGetValue(tid, out var tw) ? tw.Apply : tid));
                if (MessageBox.Show(preview, preset.Title.For(_lang), MessageBoxButton.OKCancel) == MessageBoxResult.OK)
                {
                    foreach (var tid in ids)
                    {
                        if (_engine.Tweaks.TryGetValue(tid, out var tw))
                        {
                            ApplyTweak(tw);
                        }
                    }
                }
            };
            panel.Children.Add(apply);
            ContentPanel.Children.Add(panel);
        }
    }

    private void RenderAbout()
    {
        ContentPanel.Children.Add(new TextBlock { Text = "SuperTweaker", FontSize = 20, FontWeight = FontWeights.SemiBold });
        ContentPanel.Children.Add(new TextBlock { Text = "Version 3.0.0", Margin = new Thickness(0, 4, 0, 12) });
        ContentPanel.Children.Add(new TextBlock
        {
            TextWrapping = TextWrapping.Wrap,
            Text = _lang == "ru"
                ? "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker. Марк лично разрешил использовать идеи и наработки MakuTweaker."
                : "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker. Mark personally gave permission to use MakuTweaker's ideas and work.",
        });
        var link = new Button { Content = "https://github.com/MarkAdderly/MakuTweaker", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        link.Click += (_, _) => Process.Start(new ProcessStartInfo("https://github.com/MarkAdderly/MakuTweaker") { UseShellExecute = true });
        ContentPanel.Children.Add(link);
    }

    private void RenderTools()
    {
        ContentPanel.Children.Add(new TextBlock { Text = Environment.OSVersion.ToString() });
        try
        {
            foreach (var proc in Process.GetProcesses().Take(20))
            {
                ContentPanel.Children.Add(new TextBlock { Text = $"{proc.Id} {proc.ProcessName}" });
            }
        }
        catch (Exception ex)
        {
            ContentPanel.Children.Add(new TextBlock { Text = ex.Message });
        }
    }

    private void RestartExplorer_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            foreach (var proc in Process.GetProcessesByName("explorer"))
            {
                proc.Kill();
            }
            Process.Start("explorer.exe");
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message);
        }
    }
}
