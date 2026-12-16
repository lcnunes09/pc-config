param(
    [Parameter(Mandatory)][ValidateSet('show','pin','hide','icon','desktop')][string]$Action,
    [ValidateSet('on','off')][string]$Pin = 'off'
)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class PcConfigWindow {
    delegate bool WindowCallback(IntPtr window, IntPtr state);
    [DllImport("user32.dll")] static extern bool EnumWindows(WindowCallback callback, IntPtr state);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr window, StringBuilder text, int capacity);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr window, int command);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll", SetLastError = true)] public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")] static extern IntPtr GetWindowStyle(IntPtr window, int index);
    [DllImport("user32.dll", EntryPoint = "GetWindowLongW")] static extern int GetWindowStyle32(IntPtr window, int index);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadImage(IntPtr instance, string file, uint type, int width, int height, uint flags);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr window, uint message, IntPtr type, IntPtr value, uint flags, uint timeout, out IntPtr result);

    public static IntPtr Find(int browserId) {
        IntPtr result = IntPtr.Zero;
        EnumWindows(delegate(IntPtr window, IntPtr state) {
            uint owner;
            GetWindowThreadProcessId(window, out owner);
            if (owner != browserId || !IsWindowVisible(window)) return true;
            var title = new StringBuilder(300);
            GetWindowText(window, title, title.Capacity);
            if (!title.ToString().EndsWith(" Command Center", StringComparison.Ordinal)) return true;
            result = window;
            return false;
        }, IntPtr.Zero);
        return result;
    }

    public static void SetIcon(IntPtr window, string file) {
        for (int kind = 0; kind <= 1; kind++) {
            int size = kind == 0 ? 16 : 32;
            IntPtr icon = LoadImage(IntPtr.Zero, file, 1, size, size, 0x10);
            if (icon == IntPtr.Zero) continue;
            IntPtr result;
            SendMessageTimeout(window, 0x80, new IntPtr(kind), icon, 2, 600, out result);
        }
    }

    public static bool IsTopmost(IntPtr window) {
        long bits = IntPtr.Size == 8 ? GetWindowStyle(window, -20).ToInt64() : GetWindowStyle32(window, -20);
        return (bits & 8) != 0;
    }

}
'@

$edgeProfile = Join-Path $PSScriptRoot 'edge-profile'
$browsers = Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" -OperationTimeoutSec 5 | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains($edgeProfile) -and $_.CommandLine -notlike '*--type=*'
}
$handle = [IntPtr]::Zero
foreach ($browser in $browsers) {
    $handle = [PcConfigWindow]::Find([int]$browser.ProcessId)
    if ($handle -ne [IntPtr]::Zero) { break }
}
if ($handle -eq [IntPtr]::Zero) { throw 'PC Config Desktop window was not found.' }
switch ($Action) {
    'pin' {
        $after = if ($Pin -eq 'on') { [IntPtr]::new(-1) } else { [IntPtr]::new(-2) }
        if (![PcConfigWindow]::SetWindowPos($handle, $after, 0, 0, 0, 0, 0x413)) { throw 'Could not change Always visible.' }
        if ([PcConfigWindow]::IsTopmost($handle) -ne ($Pin -eq 'on')) { throw 'Windows did not apply Always visible.' }
    }
    'hide' { $null = [PcConfigWindow]::ShowWindowAsync($handle, 7) }
    'desktop' {
        # HWND_BOTTOM, keeping size and position and avoiding window activation.
        if (![PcConfigWindow]::SetWindowPos($handle, [IntPtr]::new(1), 0, 0, 0, 0, 0x213)) {
            throw 'Could not send Nyx behind other windows.'
        }
    }
    'show' {
        if ([PcConfigWindow]::IsIconic($handle)) { $null = [PcConfigWindow]::ShowWindowAsync($handle, 9) }
        $null = [PcConfigWindow]::SetForegroundWindow($handle)
    }
    'icon' { [PcConfigWindow]::SetIcon($handle, (Join-Path $PSScriptRoot 'app.ico')) }
}
@{ pinned = [PcConfigWindow]::IsTopmost($handle) } | ConvertTo-Json -Compress
