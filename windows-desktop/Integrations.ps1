param([string]$Root, [string]$Action, [string]$InputPath, [switch]$ClientFromStdin)
$ErrorActionPreference = 'Stop'
$profile = Get-Content -LiteralPath (Join-Path $Root 'profile.json') -Raw | ConvertFrom-Json
$clientFile = Join-Path $Root 'google-client.json'
$tokenFile = Join-Path $Root 'google-token.dpapi'
$setupStatusFile = Join-Path $Root 'google-setup-status.json'

function Set-GoogleSetupStatus([string]$Phase, [string]$Message) {
    $record = @{ phase = $Phase; message = $Message; at = [DateTimeOffset]::Now.ToString('o') } | ConvertTo-Json -Compress
    $temp = $setupStatusFile + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    try {
        [IO.File]::WriteAllText($temp, $record, [Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($setupStatusFile)) { [IO.File]::Replace($temp, $setupStatusFile, [NullString]::Value) }
        else { [IO.File]::Move($temp, $setupStatusFile) }
    } finally { if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) } }
}

function Stop-GoogleSetup([string]$Message) {
    Set-GoogleSetupStatus 'failed' $Message
    [pscustomobject]@{ Kind = 'Connect'; Error = $Message }
}

function Save-GoogleAccounts($accounts) {
    Add-Type -AssemblyName System.Security
    $plain = [Text.Encoding]::UTF8.GetBytes((@{ accounts = @($accounts) } | ConvertTo-Json -Depth 5 -Compress))
    $temporary = $tokenFile + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    try {
        $encrypted = 'DPAPI1:' + [Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect(
            $plain, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser))
        [IO.File]::WriteAllText($temporary, $encrypted, [Text.Encoding]::ASCII)
        if ([IO.File]::Exists($tokenFile)) { [IO.File]::Replace($temporary, $tokenFile, [NullString]::Value) }
        else { [IO.File]::Move($temporary, $tokenFile) }
    } finally {
        if ([IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
        [Array]::Clear($plain, 0, $plain.Length)
    }
}

function Read-GoogleAccounts {
    if (!(Test-Path -LiteralPath $tokenFile)) { return }
    Add-Type -AssemblyName System.Security
    $record = (Get-Content -LiteralPath $tokenFile -Raw).Trim()
    if ($record.StartsWith('DPAPI1:')) {
        $cipher = [Convert]::FromBase64String($record.Substring(7))
        $encoding = [Text.Encoding]::UTF8
    } else {
        # Windows PowerShell's legacy ConvertFrom-SecureString format is DPAPI in hexadecimal.
        if ($record -notmatch '^(?:[a-fA-F0-9]{2})+$') { throw 'Google credentials cannot be read.' }
        $cipher = New-Object byte[] ($record.Length / 2)
        for ($index = 0; $index -lt $cipher.Length; $index++) {
            $cipher[$index] = [Convert]::ToByte($record.Substring($index * 2, 2), 16)
        }
        $encoding = [Text.Encoding]::Unicode
    }
    $plain = [Security.Cryptography.ProtectedData]::Unprotect($cipher, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    try { $saved = ConvertFrom-Json ($encoding.GetString($plain)) }
    finally { [Array]::Clear($plain, 0, $plain.Length) }
    if ($saved.PSObject.Properties['accounts']) { return @($saved.accounts) }
    if ($saved.client_id -and $saved.client_secret) { return $saved }
    # Older builds stored a separate OAuth client JSON beside the encrypted token.
    $legacy = (Get-Content -LiteralPath $clientFile -Raw | ConvertFrom-Json).installed
    $credential = [pscustomobject]@{
        client_id = $legacy.client_id; client_secret = $legacy.client_secret
        refresh_token = $saved.refresh_token; calendar = [bool]$profile.googleCalendar
    }
    if (!$credential.client_id -or !$credential.client_secret -or !$credential.refresh_token) { throw 'Google setup is incomplete.' }
    $credential
}

function Get-GoogleToken($credential) {
    Invoke-RestMethod 'https://oauth2.googleapis.com/token' -Method Post -TimeoutSec 15 -Body @{
        client_id = $credential.client_id
        client_secret = $credential.client_secret
        refresh_token = $credential.refresh_token
        grant_type = 'refresh_token'
    }
}

function Get-GoogleAccountName([string]$AccessToken) {
    $headers = @{ Authorization = 'Bearer ' + $AccessToken }
    (Invoke-RestMethod 'https://gmail.googleapis.com/gmail/v1/users/me/profile' -Headers $headers -TimeoutSec 6).emailAddress
}

function ConvertTo-Base64Url([byte[]]$bytes) {
    [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Connect-Google {
    Set-GoogleSetupStatus 'starting' 'Checking the OAuth client and preparing Google sign-in.'
    $inputJson = if ($ClientFromStdin) { [Console]::In.ReadToEnd() } else { Get-Content -LiteralPath $InputPath -Raw }
    $setup = ConvertFrom-Json $inputJson
    $existing = @(Read-GoogleAccounts)
    $client = if ($setup.useSavedClient -eq $true) { $existing | Select-Object -First 1 } else { $setup.installed }
    $calendar = if ($setup.calendar -is [bool]) { $setup.calendar } else { [bool]$profile.googleCalendar }
    if ($client.client_id -isnot [string] -or $client.client_id -cnotmatch '^[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com$' -or
        $client.client_secret -isnot [string] -or [string]::IsNullOrWhiteSpace($client.client_secret)) {
        return Stop-GoogleSetup 'Choose the OAuth JSON downloaded for a Google client of type Desktop app.'
    }
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $sha = [Security.Cryptography.SHA256]::Create()
    $listener = $null
    try {
        $bytes = New-Object byte[] 32
        $random.GetBytes($bytes)
        $verifier = ConvertTo-Base64Url $bytes
        $random.GetBytes($bytes)
        $state = ConvertTo-Base64Url $bytes
        $challenge = ConvertTo-Base64Url ($sha.ComputeHash([Text.Encoding]::ASCII.GetBytes($verifier)))
        for ($attempt = 0; $attempt -lt 5; $attempt++) {
            $redirect = 'http://127.0.0.1:' + (Get-Random -Minimum 49152 -Maximum 65535) + '/'
            $listener = [Net.HttpListener]::new()
            $listener.Prefixes.Add($redirect)
            try { $listener.Start(); break } catch {
                $listener.Close()
                if ($attempt -eq 4) { return Stop-GoogleSetup 'Nyx could not open its local sign-in callback. Restart Nyx and try again.' }
            }
        }
        $scope = 'https://www.googleapis.com/auth/gmail.metadata'
        if ($calendar) { $scope += ' https://www.googleapis.com/auth/calendar.events.readonly' }
        $query = @{
            client_id = $client.client_id; redirect_uri = $redirect; response_type = 'code'
            scope = $scope; state = $state; code_challenge = $challenge; code_challenge_method = 'S256'
            access_type = 'offline'; prompt = 'select_account consent'
        }
        $encoded = ($query.GetEnumerator() | ForEach-Object { $_.Key + '=' + [uri]::EscapeDataString([string]$_.Value) }) -join '&'
        Set-GoogleSetupStatus 'waiting' 'Waiting for Google sign-in and consent in your browser.'
        try { Start-Process ('https://accounts.google.com/o/oauth2/v2/auth?' + $encoded) }
        catch { return Stop-GoogleSetup 'Nyx could not open your default browser. Check that one is set in Windows and try again.' }
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $code = $null
        while (!$code) {
            $remaining = [Math]::Max(0, 180000 - [int]$clock.ElapsedMilliseconds)
            $pending = $listener.GetContextAsync()
            if (!$pending.Wait($remaining)) {
                return Stop-GoogleSetup 'Nyx did not receive the Google callback. Check the browser for a Google error, then try again.'
            }
            $context = $pending.Result
            $states = $context.Request.QueryString.GetValues('state')
            $valid = $context.Request.HttpMethod -eq 'GET' -and $context.Request.Url.AbsolutePath -eq '/' -and
                $states.Count -eq 1 -and $states[0] -ceq $state
            $cancelled = $false
            $googleError = $null
            if ($valid) {
                $codes = $context.Request.QueryString.GetValues('code')
                if ($codes.Count -eq 1) { $code = $codes[0] }
                $googleError = $context.Request.QueryString['error']
                $cancelled = !$code -and [bool]$googleError
            }
            $message = if ($code) { 'Google returned to Nyx. Keep Nyx open while it verifies Gmail access. This page can be closed.' }
                elseif ($cancelled) { 'Google sign-in was cancelled. Return to Nyx to try again.' }
                else { 'This request does not match the active Google sign-in.' }
            $payload = [Text.Encoding]::UTF8.GetBytes($message)
            $context.Response.StatusCode = if ($code -or $cancelled) { 200 } else { 400 }
            $context.Response.Headers['Cache-Control'] = 'no-store'
            $context.Response.Headers['Referrer-Policy'] = 'no-referrer'
            $context.Response.Headers['Content-Security-Policy'] = "default-src 'none'"
            $context.Response.ContentType = 'text/plain; charset=utf-8'
            $context.Response.ContentLength64 = $payload.Length
            try { $context.Response.OutputStream.Write($payload, 0, $payload.Length) }
            catch [Net.HttpListenerException] {}
            finally { $context.Response.Close() }
            if ($cancelled) {
                if ($googleError -eq 'admin_policy_enforced') {
                    return Stop-GoogleSetup 'Your Google Workspace administrator blocked this access.'
                }
                return Stop-GoogleSetup 'Google did not grant access. On the Google consent screen, sign in with a listed test user and allow the Gmail permission.'
            }
        }
        Set-GoogleSetupStatus 'verifying' 'Google returned to Nyx. Checking access to the inbox.'
        try {
            $token = Invoke-RestMethod 'https://oauth2.googleapis.com/token' -Method Post -TimeoutSec 15 -Body @{
                client_id = $client.client_id; client_secret = $client.client_secret; redirect_uri = $redirect
                code = $code; code_verifier = $verifier; grant_type = 'authorization_code'
            }
        } catch {
            $reason = $null
            try { $reason = (ConvertFrom-Json $_.ErrorDetails.Message -ErrorAction Stop).error } catch {}
            $message = switch ($reason) {
                'invalid_client' { 'Google rejected the client. Download a fresh JSON for the Desktop app client in your project.' }
                'invalid_grant' { 'Google rejected or expired the sign-in code. Start a new sign-in from Nyx.' }
                default { 'Google returned to Nyx, but the authorization exchange failed. Try signing in again.' }
            }
            return Stop-GoogleSetup $message
        }
        if (!$token.refresh_token) { return Stop-GoogleSetup 'Google did not grant ongoing inbox access. Start sign-in again and complete the consent screen.' }
        if ($token.scope -and 'https://www.googleapis.com/auth/gmail.metadata' -notin ($token.scope -split '\s+')) {
            return Stop-GoogleSetup 'Gmail metadata access was not granted. Reconnect and allow Gmail access on the Google consent screen.'
        }
        try { $email = Get-GoogleAccountName $token.access_token }
        catch { return Stop-GoogleSetup 'Google sign-in completed, but Gmail rejected the inbox check. Make sure Gmail API is enabled in the same project as the Desktop OAuth client.' }
        if (!$email) { return Stop-GoogleSetup 'Google did not return an inbox for this account. Check that this account has Gmail enabled.' }
        $calendarGranted = $calendar -and (!$token.scope -or 'https://www.googleapis.com/auth/calendar.events.readonly' -in ($token.scope -split '\s+'))
        $accounts = @(foreach ($saved in $existing) {
            if (!$saved.email) {
                try {
                    $previous = Get-GoogleToken $saved
                    $previousEmail = Get-GoogleAccountName $previous.access_token
                    if ($previousEmail) { $saved | Add-Member -NotePropertyName email -NotePropertyValue $previousEmail -Force }
                } catch {}
            }
            if ($saved.email -ne $email) { $saved }
        })
        $accounts += [pscustomobject]@{
            client_id = $client.client_id; client_secret = $client.client_secret
            refresh_token = $token.refresh_token; calendar = $calendarGranted; email = $email
        }
        try { Save-GoogleAccounts $accounts }
        catch { return Stop-GoogleSetup 'Gmail access was verified, but Nyx could not save it with Windows encryption. Restart Nyx and try again.' }
        # Remove only the legacy app-owned, unencrypted copy after the protected record is saved.
        [IO.File]::Delete($clientFile)
        $message = if ($calendar -and !$calendarGranted) { 'Gmail connected. Google Calendar access was not granted.' } else { 'Google account connected.' }
        Set-GoogleSetupStatus 'connected' $message
        [pscustomobject]@{ Kind = 'Connected'; Account = $email; Message = $message }
    } finally {
        if ($listener) { $listener.Close() }
        $sha.Dispose()
        $random.Dispose()
    }
}

function Read-GoogleAccount($credential) {
    try { $token = Get-GoogleToken $credential }
    catch {
        $reason = $null
        try { $reason = (ConvertFrom-Json $_.ErrorDetails.Message -ErrorAction Stop).error } catch {}
        $status = if ($reason -eq 'invalid_grant') { 'Authorization expired or was revoked. Add this same account again to reconnect.' }
            else { 'Google could not refresh this account.' }
        return [pscustomobject]@{ Account = $credential.email; Connected = $false; Status = $status; CalendarEnabled = [bool]$credential.calendar }
    }
    $headers = @{ Authorization = 'Bearer ' + $token.access_token }
    $gmail = 'https://gmail.googleapis.com/gmail/v1/users/me'
    $endpoint = 'https://gmail.googleapis.com/gmail/v1/users/me/messages'
    $messages = @()
    $account = $credential.email
    $unread = $null
    $inboxReady = $false
    $inboxStatus = 'Inbox refreshed.'
    try {
        $inbox = Invoke-RestMethod ("${endpoint}?labelIds=INBOX&maxResults=8") -Headers $headers -TimeoutSec 6
        $messages = @(foreach ($message in $inbox.messages) {
            try {
                $detail = Invoke-RestMethod "$endpoint/$($message.id)?format=metadata&metadataHeaders=Subject&metadataHeaders=From" -Headers $headers -TimeoutSec 4
            } catch {
                if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { continue }
                throw
            }
            [pscustomobject]@{
                Id = $detail.id
                Thread = $detail.threadId
                Unread = 'UNREAD' -in $detail.labelIds
                Subject = ($detail.payload.headers | Where-Object name -eq 'Subject' | Select-Object -First 1).value
                Sender = ($detail.payload.headers | Where-Object name -eq 'From' | Select-Object -First 1).value
                Received = [DateTimeOffset]::FromUnixTimeMilliseconds([long]$detail.internalDate).ToString('o')
            }
        })
        $inboxReady = $true
        try {
            if (!$account) { $account = Get-GoogleAccountName $token.access_token }
            $unread = (Invoke-RestMethod "$gmail/labels/INBOX" -Headers $headers -TimeoutSec 5).messagesUnread
        } catch {
            $inboxStatus = 'Inbox refreshed. Account or total unread count unavailable.'
        }
    } catch {
        $inboxStatus = 'Gmail could not refresh. Check that Gmail API is enabled and reconnect if needed.'
    }
    $calendarStatus = 'Calendar was not authorized for this account.'
    $events = @()
    if ($credential.calendar) {
        try {
            $now = [uri]::EscapeDataString([DateTimeOffset]::Now.ToString('o'))
            $fields = 'items(summary,start,htmlLink)'
            $calendar = Invoke-RestMethod "https://www.googleapis.com/calendar/v3/calendars/primary/events?singleEvents=true&orderBy=startTime&maxResults=6&timeMin=$now&fields=$fields" -Headers $headers -TimeoutSec 8
            $events = @($calendar.items | Where-Object { $_ })
            $calendarStatus = 'Upcoming events'
        } catch { $calendarStatus = 'Calendar unavailable. Reconnect Google if permissions changed.' }
    }
    [pscustomobject]@{
        Connected = $true; Account = $account; InboxReady = $inboxReady; CalendarEnabled = [bool]$credential.calendar
        Status = $inboxStatus; Unread = $unread; Messages = @($messages | Sort-Object Received -Descending)
        CalendarStatus = $calendarStatus; Events = $events; CheckedAt = [DateTimeOffset]::Now.ToString('o')
    }
}

function Read-Google {
    $credentials = @(Read-GoogleAccounts)
    if (!$credentials.Count) {
        return [pscustomobject]@{ Kind = 'Google'; Connected = $false; Status = 'Connect Google to watch your inbox.'; Accounts = @() }
    }
    $accounts = @(foreach ($credential in $credentials) { Read-GoogleAccount $credential })
    # Keep the original fields for older tray installs that can display a single inbox.
    $primary = $accounts | Where-Object Connected | Select-Object -First 1
    if (!$primary) { $primary = $accounts[0] }
    [pscustomobject]@{
        Kind = 'Google'; Connected = [bool]$primary.Connected; Account = $primary.Account
        Status = $primary.Status; InboxReady = $primary.InboxReady; Unread = $primary.Unread
        Messages = $primary.Messages; CalendarStatus = $primary.CalendarStatus; Events = $primary.Events
        CheckedAt = $primary.CheckedAt; Accounts = $accounts
    }
}

function Read-Office {
    $base = [uri]$profile.officeUrl
    if ($base.Host -notin @('localhost', '127.0.0.1') -or $base.Scheme -ne 'http' -or $base.UserInfo) {
        throw 'Configure a local http Agent Office URL in the PC profile.'
    }
    $arguments = @()
    if ($profile.officeWslDistro) { $arguments += @('-d', [string]$profile.officeWslDistro) }
    $line = & wsl.exe @arguments --exec sh -c 'file=${OFFICE_HOME:-"$HOME/.parks-and-recs"}/dashboard.env; if [ -r "$file" ]; then grep -m 1 "^OFFICE_TOKEN=" "$file"; fi' 2>$null
    $key = ([string]$line -replace '^OFFICE_TOKEN=', '').Trim()
    if (!$key) { throw 'Start a version of Parks & Recs that supports the read-only dashboard.' }
    $uri = [uri]::new($base, '/dashboard')
    $request = [Net.HttpWebRequest][Net.WebRequest]::Create($uri)
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 4500
    $request.ReadWriteTimeout = 4500
    $request.Headers['Authorization'] = "Bearer $key"
    $response = $request.GetResponse()
    try {
        if ([int]$response.StatusCode -ne 200) { throw 'Agent Office snapshot unavailable.' }
        $stream = $response.GetResponseStream()
        $buffer = New-Object byte[] 8192
        $body = [IO.MemoryStream]::new()
        try {
            while (($count = $stream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                if ($body.Length + $count -gt 1048576) { throw 'Agent Office snapshot exceeds its size limit.' }
                $body.Write($buffer, 0, $count)
            }
            $snapshot = [Text.Encoding]::UTF8.GetString($body.ToArray()) | ConvertFrom-Json
            if ($snapshot.type -ne 'snapshot') { throw 'Unexpected Agent Office response.' }
            [pscustomobject]@{ Kind = 'Office'; Snapshot = $snapshot }
        } finally { $body.Dispose(); $stream.Dispose() }
    } finally { $response.Dispose() }
}

function Read-Health {
    $os = Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec 5
    $processors = Get-CimInstance Win32_Processor -OperationTimeoutSec 5
    $cpu = ($processors | Measure-Object LoadPercentage -Average).Average
    $memory = ($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) / 1MB
    $total = $os.TotalVisibleMemorySize / 1MB
    $gpu = try {
        $samples = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples
        $busiest = $samples | Group-Object { $_.InstanceName -replace '^pid_\d+_', '' } |
            ForEach-Object { ($_.Group | Measure-Object CookedValue -Sum).Sum } |
            Measure-Object -Maximum
        '{0:N0}%' -f [Math]::Min(100, $busiest.Maximum)
    } catch { 'unavailable' }
    $parts = @('CPU {0:N0}%  |  GPU {1}' -f $cpu, $gpu)
    $parts += 'RAM {0:N1} / {1:N1} GB' -f $memory, $total
    $storage = @(Get-PhysicalDisk -ErrorAction SilentlyContinue | Where-Object MediaType -eq SSD | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue |
        Where-Object { $_.Temperature -gt 0 } | ForEach-Object Temperature)
    if (!$storage.Count -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'SsdTemperature.ps1'))) {
        try { $storage = @(& (Join-Path $PSScriptRoot 'SsdTemperature.ps1') | ForEach-Object Temperature) }
        catch { $storage = @() }
    }
    $parts += if ($storage.Count) { 'SSD {0} C' -f ($storage | Measure-Object -Maximum).Maximum } else { 'SSD temperature unavailable' }
    $battery = Get-CimInstance Win32_Battery -OperationTimeoutSec 5 | Select-Object -First 1
    if ($battery -and $null -ne $battery.EstimatedChargeRemaining) { $parts += "Battery $($battery.EstimatedChargeRemaining)%" }
    [pscustomobject]@{ Kind = 'Health'; Text = $parts -join "`n" }
}

function Wait-WindowsOperation($Operation, [type]$ResultType, $AsTask) {
    $task = $AsTask.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    if (!$task.Wait(5000)) { throw 'Windows media session request timed out.' }
    $task.Result
}

function Read-Media([string]$Command) {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
    $metadataType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $manager = Wait-WindowsOperation ($managerType::RequestAsync()) $managerType $asTask
    $spotify = $manager.GetSessions() | Where-Object SourceAppUserModelId -Match 'Spotify' | Select-Object -First 1
    $session = if ($spotify) { $spotify } else { $manager.GetCurrentSession() }
    if (!$session) { return [pscustomobject]@{ Kind = 'Media'; Text = 'No Windows media session' } }
    $operation = switch ($Command) {
        'MediaPlay' { $session.TryTogglePlayPauseAsync() }
        'MediaPrevious' { $session.TrySkipPreviousAsync() }
        'MediaNext' { $session.TrySkipNextAsync() }
    }
    if ($operation -and !(Wait-WindowsOperation $operation ([bool]) $asTask)) {
        return [pscustomobject]@{ Kind = 'Media'; Text = 'This media session did not accept the control.' }
    }
    $media = Wait-WindowsOperation ($session.TryGetMediaPropertiesAsync()) $metadataType $asTask
    $source = if ($spotify) { 'Spotify' } else { 'Windows media' }
    $playing = if ($media.Title) { @($media.Title, $media.Artist) | Where-Object { $_ } } else { 'Waiting for a track' }
    [pscustomobject]@{ Kind = 'Media'; Text = $source + ': ' + ($playing -join ' | ') }
}

try {
    switch ($Action) {
        'Connect' { Connect-Google }
        'Google' { Read-Google }
        'Office' { Read-Office }
        'Health' { Read-Health }
        { $_ -in 'Media','MediaPlay','MediaPrevious','MediaNext' } { Read-Media $_ }
    }
} catch {
    $message = switch ($Action) {
        'Office' { 'Agent Office unavailable. Check that Parks & Recs is running in WSL and the profile URL is correct.' }
        'Connect' { 'Nyx could not finish Google sign-in. Check the result in your browser and try again.' }
        'Google' { 'Google refresh failed. Check the connection or reconnect Google.' }
        'Health' { 'Windows hardware counters are unavailable.' }
        { $_ -in 'Media','MediaPlay','MediaPrevious','MediaNext' } { 'Windows media session unavailable.' }
    }
    if ($Action -eq 'Connect') {
        try { Set-GoogleSetupStatus 'failed' $message } catch {}
    }
    [pscustomobject]@{ Kind = $Action; Error = $message }
}
