#Requires -Version 5.1
param([switch]$Start)
$ErrorActionPreference = 'Stop'
$node = (Get-Command node.exe -ErrorAction Stop).Source
$destination = Join-Path $env:LOCALAPPDATA 'PcConfigDesktop'
$null = New-Item -ItemType Directory -Path $destination -Force
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in @($owner, [Security.Principal.SecurityIdentifier]::new('S-1-5-18'), [Security.Principal.SecurityIdentifier]::new('S-1-5-32-544'))) {
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
}
[IO.DirectoryInfo]::new($destination).SetAccessControl($acl)
# Every file the app needs at run time. A test in tests/ checks this list
# against the folder, so a new script can't be forgotten here.
$files = @('server.cjs','index.html','desktop.css','desktop.js','WindowMode.ps1','WindowsStatus.ps1','app.ico',
    'Screenshots.cjs','screenshots.js','ScreenshotOcr.ps1','Integrations.ps1','SsdTemperature.ps1') |
    ForEach-Object { Join-Path $PSScriptRoot $_ }
Copy-Item -LiteralPath $files -Destination $destination -Force
# Ambience recordings are downloaded (not stored in git) and kept only when
# their SHA-256 matches ambience.json, so a changed or tampered file is never
# used. A failed download is not fatal: that sound just shows an error in the app.
$ambience = Join-Path $destination 'ambience'
$null = New-Item -ItemType Directory -Path $ambience -Force
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'ambience.json') -Raw | ConvertFrom-Json
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
foreach ($track in $manifest.tracks) {
    $target = Join-Path $ambience $track.file
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $track.sha256) { continue }
    $download = $target + '.download'
    try {
        Invoke-WebRequest -Uri $track.url -OutFile $download -UseBasicParsing -UserAgent 'pc-config-desktop-installer (https://github.com/lcnunes09/pc-config)'
        $hash = (Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash
        if ($hash -ne $track.sha256) { throw "SHA-256 was $hash, expected $($track.sha256)" }
        Move-Item -LiteralPath $download -Destination $target -Force
    } catch {
        Write-Warning "Skipped ambience $($track.file): $($_.Exception.Message)"
    } finally {
        if (Test-Path -LiteralPath $download) { Remove-Item -LiteralPath $download -Force }
    }
}
$launcher = Join-Path $destination 'PC Config Desktop.exe'
$launcherBuild = Join-Path $destination ('launcher-' + [guid]::NewGuid().ToString('N') + '.exe')
try {
    Add-Type -TypeDefinition (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Launcher.cs') -Raw) -OutputAssembly $launcherBuild -OutputType WindowsApplication
    if ([IO.File]::Exists($launcher)) { [IO.File]::Replace($launcherBuild, $launcher, [NullString]::Value) }
    else { [IO.File]::Move($launcherBuild, $launcher) }
} finally {
    if ([IO.File]::Exists($launcherBuild)) { [IO.File]::Delete($launcherBuild) }
}
$profile = Join-Path $destination 'profile.json'
if (!(Test-Path -LiteralPath $profile)) {
    $old = Join-Path $env:LOCALAPPDATA 'PcConfigTray'
    # Move settings over from the older PC Config Tray app when it was installed.
    if (!(Test-Path -LiteralPath (Join-Path $old 'profile.json'))) { $old = $PSScriptRoot }
    $sourceProfile = Join-Path $old 'profile.json'
    if (!(Test-Path -LiteralPath $sourceProfile)) { $sourceProfile = Join-Path $old 'profile.example.json' }
    Copy-Item -LiteralPath $sourceProfile -Destination $profile
    foreach ($item in 'state.json','google-client.json','google-token.dpapi') {
        $source = Join-Path $old $item
        if (Test-Path -LiteralPath $source) { Copy-Item -LiteralPath $source -Destination $destination }
    }
}
$settings = Get-Content -LiteralPath $profile -Raw | ConvertFrom-Json
$pictures = [Environment]::GetFolderPath('MyPictures')
if ($pictures -and $settings.screenshotDirectory -eq (Join-Path $pictures 'Nyx Screenshots') -and
    !(Test-Path -LiteralPath $settings.screenshotDirectory) -and !(Test-Path -LiteralPath (Join-Path $destination 'screenshot-index'))) {
    $settings.PSObject.Properties.Remove('screenshotDirectory')
    $temporary = $profile + '.tmp'
    $settings | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $temporary -Encoding UTF8
    [IO.File]::Replace($temporary, $profile, [NullString]::Value)
}
$shell = New-Object -ComObject WScript.Shell
$locations = 'Programs','DesktopDirectory' | ForEach-Object { [Environment]::GetFolderPath($_) }
foreach ($location in $locations | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique) {
    $shortcut = $shell.CreateShortcut((Join-Path $location 'PC Config Desktop.lnk'))
    $shortcut.TargetPath = $launcher
    $shortcut.Arguments = '"' + $node + '"'
    $shortcut.IconLocation = (Join-Path $destination 'app.ico') + ',0'
    $shortcut.WorkingDirectory = $destination
    $shortcut.WindowStyle = 1
    $shortcut.Save()
}
if ($Start) {
    Start-Process -FilePath $launcher -ArgumentList ('"' + $node + '"') -WindowStyle Hidden
}
Write-Output "Installed PC Config Desktop at $destination"
