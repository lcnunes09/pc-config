# Windows Terminal styling (optional)

These settings apply on the **Windows** side for a matching look with your WSL zsh theme (cyan accents, dark background).

## Font (recommended for Powerlevel10k icons)

1. Download [MesloLGS NF](https://github.com/romkatv/powerlevel10k#meslo-nerd-font-patched-for-powerlevel10k) fonts
2. Install the `.ttf` files on Windows (right-click → Install)
3. In Windows Terminal: Settings → Profiles → Ubuntu → Appearance → Font face → `MesloLGS NF`

## Color scheme

Copy the `pc-config` profile snippet from `settings.fragment.json` into your Windows Terminal settings:

- Open **Settings** → **Open JSON file**
- Under `profiles.list`, find your Ubuntu/WSL profile and merge the `appearance` and `colorScheme` fields, **or**
- Add the `schemes` entry from the fragment to your top-level `schemes` array and set `"colorScheme": "pc-config"` on the WSL profile

Restart the terminal after saving.

For the matching Zsh theme, add the **Dark Night Purple** scheme from
`settings.fragment.json` and select it under your profile's **Appearance > Color scheme**.
