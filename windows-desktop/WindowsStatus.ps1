param([string]$Root, [ValidateSet('Status','Downloads','Wsl','OneDrive','Steam','Xbox','Telegram','Discord','CloseTelegram','CloseDiscord')][string]$Action)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
$profile = Get-Content -LiteralPath (Join-Path $Root 'profile.json') -Raw | ConvertFrom-Json

function Get-OneDriveFolder {
    foreach ($path in @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial)) {
        if ($path -and [IO.Directory]::Exists($path)) { return $path }
    }
}

function Get-SocialTarget([string]$Name, [string]$Protocol, [string]$Uri) {
    $entry = Get-StartApps -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -in $Name, "$Name Desktop" } | Select-Object -First 1
    if ($entry) { return 'shell:AppsFolder\' + $entry.AppID }
    if (Test-Path "Registry::HKEY_CLASSES_ROOT\$Protocol") { return $Uri }
}

$session = [Diagnostics.Process]::GetCurrentProcess().SessionId
if ($Action -in 'CloseTelegram','CloseDiscord') {
    $name = $Action.Substring(5)
    $windows = @(Get-Process -Name $name -ErrorAction SilentlyContinue |
        Where-Object { $_.SessionId -eq $session -and $_.MainWindowHandle -ne 0 })
    if (!$windows.Count) { @{ message = "No open $name window was found." } | ConvertTo-Json -Compress; return }
    $requested = @($windows | Where-Object { $_.CloseMainWindow() }).Count
    if (!$requested) { @{ error = "$name could not close its window." } | ConvertTo-Json -Compress; return }
    @{ message = "Asked $name to close its window." } | ConvertTo-Json -Compress
    return
}

if ($Action -ne 'Status') {
    $target = switch ($Action) {
        Downloads { 'shell:Downloads' }
        Wsl { '\\wsl.localhost\' }
        OneDrive { Get-OneDriveFolder }
        Telegram { Get-SocialTarget 'Telegram' 'tg' 'tg://' }
        Discord { Get-SocialTarget 'Discord' 'discord' 'discord://-/channels/@me' }
        Steam {
            if (Test-Path 'Registry::HKEY_CLASSES_ROOT\steam') { 'steam://open/games' }
        }
        Xbox {
            $app = Get-AppxPackage -Name Microsoft.GamingApp | Select-Object -First 1
            if ($app) { 'shell:AppsFolder\' + $app.PackageFamilyName + '!Microsoft.Xbox.App' }
        }
    }
    if (!$target) { @{ error = "$Action is unavailable on this PC." } | ConvertTo-Json -Compress; return }
    Start-Process -FilePath (Join-Path $env:SystemRoot 'explorer.exe') -ArgumentList ('"' + $target + '"')
    @{ ok = $true } | ConvertTo-Json -Compress
    return
}

$distros = @()
$wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
$wslStatus = 'WSL unavailable'
if ($wsl) {
    $env:WSL_UTF8 = '1'
    $output = & $wsl.Source --list --verbose 2>$null
    if ($LASTEXITCODE -eq 0) {
        $distros = @(foreach ($line in $output) {
            if (($line -replace '\x00', '') -match '^\s*(?<default>\*)?\s*(?<name>.+?)\s{2,}(?<state>\S.*?)\s{2,}(?<version>[12])\s*$') {
                @{ name = $Matches.name; state = $Matches.state; version = $Matches.version; default = [bool]$Matches.default }
            }
        })
        $wslStatus = if ($distros.Count) { 'Distributions detected' } else { 'No distributions detected' }
    } else { $wslStatus = 'No distributions available' }
}

$startApps = $null
$games = @(foreach ($process in Get-Process | Where-Object { $_.SessionId -eq $session -and $_.MainWindowHandle -ne 0 }) {
    $file = $process.Path
    $custom = $profile.gameProcesses
    $listed = $custom -and $custom.PSObject.Properties[$process.ProcessName]
    if ($listed) { [string]$custom.PSObject.Properties[$process.ProcessName].Value }
    elseif ($file -match '\\steamapps\\common\\([^\\]+)\\' -or $file -match '\\XboxGames\\([^\\]+)\\Content\\') {
        if ($process.MainWindowTitle) { $process.MainWindowTitle } else { $Matches[1] }
    }
    elseif ($file -match '\\WindowsApps\\(?<package>[^\\_]+)_[^\\]+_(?<publisher>[^\\_]+)\\') {
        $family = $Matches.package + '_' + $Matches.publisher
        $relative = $file.Substring($Matches[0].Length + $file.IndexOf($Matches[0]))
        $packageFolder = $file.Substring(0, $file.Length - $relative.Length)
        $gameConfig = Join-Path $packageFolder 'MicrosoftGame.config'
        if ([IO.File]::Exists($gameConfig) -or [IO.File]::Exists((Join-Path (Split-Path $file -Parent) 'MicrosoftGame.config'))) {
            if ($null -eq $startApps) { $startApps = @(Get-StartApps -ErrorAction SilentlyContinue) }
            $app = $startApps | Where-Object { $_.AppID -like ($family + '!*') } | Select-Object -First 1
            if ($app.Name) { $app.Name } else { $process.MainWindowTitle }
        }
    }
})
$oneDriveFolder = Get-OneDriveFolder
$oneDriveRunning = [bool](Get-Process OneDrive -ErrorAction SilentlyContinue | Where-Object SessionId -eq $session)
$oneDrive = if (!$oneDriveFolder) { 'No sync folder detected' } elseif ($oneDriveRunning) { 'Sync client running' } else { 'Sync client stopped' }
@{ wsl = @{ status = $wslStatus; distros = $distros }; games = @($games | Select-Object -Unique); oneDrive = $oneDrive } |
    ConvertTo-Json -Depth 5 -Compress
