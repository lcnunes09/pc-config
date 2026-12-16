param([Parameter(Mandatory)][string]$ImagePath)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$fileType = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$streamType = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
$decoderType = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$bitmapType = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$engineType = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$resultType = [Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-OcrOperation($Operation, [type]$Type) {
    $task = $asTask.MakeGenericMethod($Type).Invoke($null, @($Operation))
    if (!$task.Wait(8000)) { throw 'Windows OCR timed out.' }
    $task.Result
}

$engine = $engineType::TryCreateFromUserProfileLanguages()
if (!$engine) { throw 'Install a Windows OCR language pack that matches one of your preferred languages.' }
$file = Wait-OcrOperation ($fileType::GetFileFromPathAsync($ImagePath)) $fileType
$stream = Wait-OcrOperation ($file.OpenReadAsync()) $streamType
$bitmap = $null
try {
    $decoder = Wait-OcrOperation ($decoderType::CreateAsync($stream)) $decoderType
    $limit = $engineType::MaxImageDimension
    $transform = [Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::new()
    if ($decoder.PixelWidth -gt 12000 -or $decoder.PixelHeight -gt 12000 -or
        [long]$decoder.PixelWidth * $decoder.PixelHeight -gt 40000000) { throw 'Image dimensions exceed the OCR limit.' }
    $ratio = [Math]::Min(1.0, $limit / [double][Math]::Max($decoder.PixelWidth, $decoder.PixelHeight))
    $transform.ScaledWidth = [Math]::Max(1, [Math]::Floor($decoder.PixelWidth * $ratio))
    $transform.ScaledHeight = [Math]::Max(1, [Math]::Floor($decoder.PixelHeight * $ratio))
    $bitmap = Wait-OcrOperation ($decoder.GetSoftwareBitmapAsync(
        [Windows.Graphics.Imaging.BitmapPixelFormat, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::Bgra8,
        [Windows.Graphics.Imaging.BitmapAlphaMode, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::Ignore,
        $transform,
        [Windows.Graphics.Imaging.ExifOrientationMode, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::RespectExifOrientation,
        [Windows.Graphics.Imaging.ColorManagementMode, Windows.Graphics.Imaging, ContentType=WindowsRuntime]::DoNotColorManage
    )) $bitmapType
    $result = Wait-OcrOperation ($engine.RecognizeAsync($bitmap)) $resultType
    @{ text = ($result.Lines | ForEach-Object Text) -join "`n" } | ConvertTo-Json -Compress
} finally {
    if ($bitmap) { $bitmap.Dispose() }
    $stream.Dispose()
}
