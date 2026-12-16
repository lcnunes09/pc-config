# PC Config Desktop

The Windows desktop panel is an optional part of pc-config. It opens a standalone app window using Microsoft Edge. **Always visible** toggles whether it stays above other app windows. **Hide** minimizes it. Click the desktop icon, Start menu shortcut, or taskbar entry to bring it back. Windows Show Desktop can hide the panel with other windows.

The **Do not disturb** shortcut in Overview opens Windows Settings → System → Notifications, where you can toggle the Windows setting.

Install Node.js 22 or newer and Microsoft Edge, then run this from Windows PowerShell in the repository:

```powershell
powershell.exe -NoProfile -File .\windows-desktop\install.ps1 -Start
```

Open **PC Config Desktop** from Start after installation. The WSL terminal installer (`install.sh`) remains a separate command. Run the installer again to update; it keeps your profile, tasks and Google connection.

The installer downloads the three ambience recordings from Wikimedia Commons and keeps each one only if its SHA-256 matches `ambience.json`. If a download fails, the installer warns and carries on, and only that sound is unavailable.

The per-PC profile is at `%LOCALAPPDATA%\PcConfigDesktop\profile.json`. The desktop window defaults to the Windows computer name and uses the local profile's theme and pet settings. On first install, it copies the profile, tasks, pet progress, and Google setup of the older PC Config Tray app (`%LOCALAPPDATA%\PcConfigTray`) if present, otherwise it starts from `profile.example.json`.

The System and Agent Office views use live Windows counters and the local Parks & Recs server. Gmail and Calendar require a Google Desktop OAuth client and browser consent. Use **Connect Google** in Gmail. The desktop Focus timer preserves its deadline and recent session history across restarts. In Focus, you can hide the Overview Gmail card and social links for the session and open Windows notification settings. Generated ambience runs while the window is open.

Agent Office requires a Parks & Recs build with the read-only `/dashboard` endpoint. It creates a separate `dashboard.env` key in its WSL office directory at startup.

### Screenshots

Open **Screenshots** and choose **Take a snip** to open the Windows snipping overlay. Return to Nyx and press Ctrl+V, or choose an existing PNG or JPEG up to 15 MB. Select a folder and optionally name the image before saving. The library supports previewing, renaming, moving, extracting text with Windows OCR, and copying a local file link. It saves its own copy and doesn't change the original snip or uploaded image. A local file link only works where the file is accessible.

The default library is `%LOCALAPPDATA%\PcConfigDesktop\Screenshots`. The installer keeps an existing library and any custom folder. Set `screenshotDirectory` in your local profile to choose a different absolute folder, including a synced one if desired. The library accepts up to 500 images and 512 MB total, with each image capped at 12,000 pixels per side and 40 megapixels.

### Google connection

Open **Gmail → Set up Google** to see links and instructions for creating your own Google Cloud project, enabling Gmail and optionally Calendar, configuring consent, and downloading a **Desktop app** client JSON. Select that file inside Nyx and finish authorization in your system browser. External Google Cloud projects in Testing issue refresh tokens that generally expire after seven days for these scopes.

Nyx requests Gmail metadata and optional read-only Calendar access. Google sign-in uses PKCE and a loopback callback checked against a one-time state. Nyx stores the OAuth client and refresh token together using Windows DPAPI for the current Windows user. The dashboard passes the chosen file contents to its local worker in memory. Keep the original downloaded JSON private and use Google's third-party connections page to revoke access.

Nyx refreshes once a minute while open, with a manual refresh in Gmail and a count of newly detected unread arrivals on Overview.

To add a second Gmail account, add both addresses to **Test users** if your project is in External Testing. Connect the first account with the Desktop client JSON. Then open **Add or reconnect account → Sign in with another account** and pick your second Google account. Nyx reuses the protected client configuration. The **All accounts** inbox combines messages and labels each with its source account. The inbox dropdown lets you see just one account. Calendar access is chosen separately at each sign-in, and reconnecting one account preserves the others.

SSD temperature uses Windows storage reliability counters when available. If those are unavailable, the collector tries a read-only NVMe SMART composite temperature query.

### Windows status and Quick launch

Overview shows WSL distributions, the OneDrive sync client state, and detected games. System shows individual distribution states and WSL versions. Nyx identifies visible game processes in standard Steam and Xbox library paths and packaged Xbox games that include MicrosoftGame.config. For other installs, add a `gameProcesses` object to your local profile, mapping an executable name without `.exe` to the label you want displayed. OneDrive reports the local client state and links to the sync folder for per-file status.

Launch includes Downloads, WSL files, OneDrive, installed Steam and Xbox clients, and the projects from your profile.

### Clipboard and weather

Clipboard saves text you choose to add. Enter a snippet name to keep it as a named snippet. Nyx keeps up to 100 recent entries and 100 named snippets on this PC, without monitoring copies in the background.

Choose a city in Overview to enable weather. Nyx sends the searched city and the selected coordinates to Open-Meteo and displays temperature, humidity, the daily UV high, sunset, and modeled US AQI.

GitHub notifications are loaded on demand from GitHub CLI in WSL. Nyx lists recent unread entries and links to the GitHub inbox. Focus also tracks optional five-minute breaks separately from focus time.

Screenshots can paste an image on demand, prefill the filename, suggest a name from local Windows OCR, and suggest a folder based on game or focus activity. Review these suggestions before saving. Focus can open Telegram and Discord from their Windows registrations or open their web versions. Close window sends a normal Windows close request, which may leave the app in its notification area.

### Ambience recordings

Nyx uses public-domain recordings for Rain, Cafe, and Forest, downloaded at install time (see `ambience.json`). It crossfades the loop boundary. White and brown noise are generated locally.

- Rain by ezwa (https://commons.wikimedia.org/wiki/File:Rain_(1).ogg)
- Restaurant Ambience by stephan (https://commons.wikimedia.org/wiki/File:Restaurant_ambience.ogg)
- Forest ambience by nille (https://commons.wikimedia.org/wiki/File:20090610_0_ambience.ogg)

The Nocturne Home dashboard uses the existing profile and integrations. Its performance drawer shows sampled GPU load. Send to desktop lowers the regular Nyx window behind other windows without activating it. Reopen from the taskbar or shortcut to interact with it again.
