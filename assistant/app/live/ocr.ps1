# Windows' built-in text recognition. Reads one base64 PNG per line from stdin and answers with
# one JSON line: [{"text": "...", "words": [["word", x, y, w, h], ...]}, ...] in image pixels.
# Images arrive through the pipe only. Nothing is written to disk.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType = WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1

function Wait-Op($operation, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    $null = $task.Wait(-1)
    $task.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { [Console]::Out.WriteLine('{"error":"no language"}'); exit 1 }
[Console]::Out.WriteLine('{"ready":"' + $engine.RecognizerLanguage.LanguageTag + '"}')
[Console]::Out.Flush()

while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        $bytes = [Convert]::FromBase64String($line)
        $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
        $writer = New-Object Windows.Storage.Streams.DataWriter($stream.GetOutputStreamAt(0))
        $writer.WriteBytes($bytes)
        $null = Wait-Op ($writer.StoreAsync()) ([uint32])
        $null = Wait-Op ($writer.FlushAsync()) ([bool])
        $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $lines = @(foreach ($l in $result.Lines) {
            @{ text = $l.Text; words = @(foreach ($w in $l.Words) {
                $r = $w.BoundingRect
                , @($w.Text, [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height) }) }
        })
        $bitmap.Dispose(); $writer.Dispose(); $stream.Dispose()
        [Console]::Out.WriteLine((ConvertTo-Json -InputObject $lines -Depth 6 -Compress))
    } catch {
        [Console]::Out.WriteLine('{"error":"unreadable image"}')
    }
    [Console]::Out.Flush()
}
