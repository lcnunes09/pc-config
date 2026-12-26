# Windows Terminal styling (optional)

These settings apply on the **Windows** side for a matching look with your WSL zsh theme (cyan accents, dark background).

## Font (recommended for Powerlevel10k icons)

1. Download [MesloLGS NF](https://github.com/romkatv/powerlevel10k#meslo-nerd-font-patched-for-powerlevel10k) fonts
2. Install the `.ttf` files on Windows (right-click → Install)
3. In Windows Terminal: Settings → Profiles → Ubuntu → Appearance → Font face → `MesloLGS NF`
   (or merge the `profiles.defaults.font` block from `settings.fragment.json`, which sets it for every profile)

## Color scheme

Copy the `pc-config` profile snippet from `settings.fragment.json` into your Windows Terminal settings:

- Open **Settings** → **Open JSON file**
- Add the entries of `schemes` from the fragment to your own top-level `schemes` array
- Under `profiles.list`, find your Ubuntu/WSL profile and set `"colorScheme": "pc-config"` on it (or pick the scheme in Settings → Profiles → Ubuntu → Appearance → Color scheme)

Restart the terminal after saving.

For the matching Zsh theme (see **Dark Night Purple theme** in the main README), use the
**Dark Night Purple** scheme from the same fragment instead, and select it under your
profile's **Appearance > Color scheme**.
