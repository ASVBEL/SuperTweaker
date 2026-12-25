using System.Text.Json.Serialization;

namespace SuperTweaker.Core;

public sealed class LocalizedText
{
    [JsonPropertyName("ru")] public string Ru { get; set; } = "";
    [JsonPropertyName("en")] public string En { get; set; } = "";
    public string For(string lang) => lang == "en" ? (string.IsNullOrWhiteSpace(En) ? Ru : En) : (string.IsNullOrWhiteSpace(Ru) ? En : Ru);
}

public sealed class Tweak
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("category")] public string Category { get; set; } = "";
    [JsonPropertyName("ui_category")] public string UiCategory { get; set; } = "system";
    [JsonPropertyName("title")] public LocalizedText Title { get; set; } = new();
    [JsonPropertyName("description")] public LocalizedText Description { get; set; } = new();
    [JsonPropertyName("risk")] public string Risk { get; set; } = "safe";
    [JsonPropertyName("reversible")] public bool Reversible { get; set; }
    [JsonPropertyName("requires_restart")] public string RequiresRestart { get; set; } = "none";
    [JsonPropertyName("requires_admin")] public bool RequiresAdmin { get; set; }
    [JsonPropertyName("check")] public string Check { get; set; } = "";
    [JsonPropertyName("apply")] public string Apply { get; set; } = "";
    [JsonPropertyName("undo")] public string Undo { get; set; } = "";
    [JsonPropertyName("check_applied")] public string? CheckApplied { get; set; }
    [JsonPropertyName("control_type")] public string ControlType { get; set; } = "toggle";
    [JsonPropertyName("tags")] public List<string> Tags { get; set; } = new();
}

public sealed class Preset
{
    [JsonPropertyName("id")] public string Id { get; set; } = "";
    [JsonPropertyName("title")] public LocalizedText Title { get; set; } = new();
    [JsonPropertyName("summary")] public LocalizedText Summary { get; set; } = new();
    [JsonPropertyName("tweaks")] public Dictionary<string, List<string>> Tweaks { get; set; } = new();
}

public sealed class CommandResult
{
    public string TweakId { get; set; } = "";
    public string Op { get; set; } = "";
    public int ExitCode { get; set; }
    public string Stdout { get; set; } = "";
    public string Stderr { get; set; } = "";
    public string? ExceptionType { get; set; }
    public string Timestamp { get; set; } = DateTimeOffset.Now.ToString("o");
}
