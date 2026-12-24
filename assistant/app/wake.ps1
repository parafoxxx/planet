# Listens for “Hey Planet” with the offline Windows speech recogniser and prints one JSON line
# per detection. Audio never leaves this PC here: Planet records the request itself afterwards.
#   -Wave <file>  read a WAV file instead of the microphone (for tests)
param([string]$Wave = "", [double]$MinWord = 0.85, [switch]$Live)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine((New-Object System.Globalization.CultureInfo("en-US")))
$wake = New-Object System.Speech.Recognition.Choices
$wake.Add([string[]]@("hey planet", "hi planet", "okay planet", "ok planet", "hello planet"))
$plain = New-Object System.Speech.Recognition.Grammar((New-Object System.Speech.Recognition.GrammarBuilder($wake)))
$plain.Name = "wake"
$more = New-Object System.Speech.Recognition.GrammarBuilder($wake)
$more.AppendWildcard()
$command = New-Object System.Speech.Recognition.Grammar($more)
$command.Name = "command"
$engine.LoadGrammar($plain)
$engine.LoadGrammar($command)
if ($Live) {
    $stops = New-Object System.Speech.Recognition.Choices
    $stops.Add([string[]]@("stop", "pause", "wait", "planet stop"))
    $halt = New-Object System.Speech.Recognition.Grammar((New-Object System.Speech.Recognition.GrammarBuilder($stops)))
    $halt.Name = "interrupt"
    $engine.LoadGrammar($halt)
}
if ($Wave) { $engine.SetInputToWaveFile($Wave) } else { $engine.SetInputToDefaultAudioDevice() }

function Report($kind, $result) {
    if ($Live -and $result.Grammar.Name -eq "interrupt") {
        if ($kind -eq "said" -and $result.Confidence -ge 0.65) {
            [Console]::Out.WriteLine('{"kind":"said","text":"stop","ms":0}')
            [Console]::Out.Flush()
        }
        return
    }
    # The second word is “planet”: its own confidence separates it from “hey there” or “hey bro”.
    $words = @($result.Words)
    if ($words.Count -lt 2 -or $words[1].Text -ne "planet" -or $words[1].Confidence -lt $MinWord) { return }
    $ms = 0
    if ($result.Audio) { $ms = [int]$result.Audio.Duration.TotalMilliseconds }
    $line = @{ kind = $kind; grammar = $result.Grammar.Name; word = [math]::Round($words[1].Confidence, 2);
               ms = $ms; text = $result.Text } | ConvertTo-Json -Compress
    [Console]::Out.WriteLine($line)
    [Console]::Out.Flush()
}

Register-ObjectEvent $engine SpeechHypothesized -SourceIdentifier hyp | Out-Null
Register-ObjectEvent $engine SpeechRecognized -SourceIdentifier rec | Out-Null
Register-ObjectEvent $engine RecognizeCompleted -SourceIdentifier done | Out-Null
$engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
[Console]::Out.WriteLine('{"kind":"ready"}')
[Console]::Out.Flush()
while ($true) {
    $event = Wait-Event
    Remove-Event -EventIdentifier $event.EventIdentifier
    switch ($event.SourceIdentifier) {
        "hyp" { Report "heard" $event.SourceEventArgs.Result }
        "rec" { Report "said" $event.SourceEventArgs.Result }
        "done" { [Console]::Out.WriteLine('{"kind":"end"}'); [Console]::Out.Flush(); exit 0 }
    }
}
