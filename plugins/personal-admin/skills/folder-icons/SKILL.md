---
name: folder-icons
description: Give a folder a custom Finder icon in Dana's house style, a macOS folder filled with the organization's brand color and its real logo knocked out in white, centered and sized to match every other folder. Works for firms, past employers, schools and programs, and for Finder aliases. Use when Dana makes a new firm or school folder, says "add an icon to <folder>", "make the folder icon match the brand", "fix the folder icons", "make an alias", or runs /folder-icons.
---

# Folder icons

House style: every folder in `<career_root>/Firms & Organizations/` and `Academics/Institutions/` (and their key subfolders, e.g. `UNC/Kenan-Flagler Undergraduate Business Program`) uses the same macOS folder shape, filled with the brand color, with the organization's **real logo from the internet in white**, centered slightly below middle and fit to the same box (600×250 of a 1024 canvas). Dana asked for real pulled logos, not letters. Use a white Didot monogram (`make_icon.js ... text`) only when no usable logo exists or Dana's own project has none (e.g. Resale & Rental "R&R"). Small sites often serve their mark from a second domain or the App Store (`itunes.apple.com/lookup?id=<app id>` → artworkUrl512).

`firms.tsv` lists every folder done so far: name, brand hex, and `logo` or `text:<monogram>`.

## Steps

1. **Color.** Check `firms.tsv`. For a new one, sample the main color from the logo or favicon (`https://www.google.com/s2/favicons?domain=<domain>&sz=256`) or the site's `theme-color`. Black brands use `1f1f1f`. Add a row to `firms.tsv`.
2. **Logo.** In this order:
   - Wikimedia Commons: search `File:<name> logo` via the Commons API (`list=search&srnamespace=6`), then download `https://commons.wikimedia.org/wiki/Special:FilePath/<file>?width=1200`. Send a generic User-Agent.
   - The organization's homepage: grep the HTML for `src="...logo....svg|png"`, or the first inline `<svg>` in the header.
   - Prefer the wordmark (or a compact mark for schools: UNC interlock, Exeter "E"). Crop out long taglines/lockups so the logo reads at folder size.
   - SVGs that NSImage won't size (negative dims error) or that are white-on-transparent: strip `<mask>`/`<defs>`/`clip-path`, swap `fill="white"` to black, or pass `alpha` as the last arg.
3. **Back up** the current icon once: `osascript -l JavaScript tools/get_icon.js "<folder>" "<iCloud>/Misc./Folder Icon Backups/<name> - original.png"`
4. **Make it:** `osascript -l JavaScript tools/logo_icon.js <logo.png|svg> <hex> <out.png> <plain folder> [maxW] [maxH] [alpha]`
   - The logo's background is knocked out (edge color, or near-white for transparent logos), the rest turns white, trimmed, and fit to maxW×maxH (default 600×250). Very wide wordmarks (Bank of America, Citadel) use 760; tall/square marks (UNC, Kenan-Flagler) use maxH 340–380.
   - `<plain folder>` is any folder with the default icon (base shape).
   - Monogram fallback: `osascript -l JavaScript tools/make_icon.js none <hex> text <out.png> "<letters>" <plain folder> mono`
5. **Show Dana a contact sheet** of the PNGs before applying many at once.
6. **Apply:** `osascript -l JavaScript tools/set_icon.js <out.png> "<folder>"` (prints `set`). Render several in parallel with `&` + `wait` (each takes ~20 s).

## Aliases

Rule: the real folder lives with its institution or firm (UNC clubs live in `Academics/Institutions/UNC/`); aliases are the shortcuts. Student-club logos: Heel Life API `https://heellife.unc.edu/api/discovery/search/organizations?top=6&query=<name>` → `ProfilePicture` → `https://se-images.campuslabs.com/clink/images/<ProfilePicture>?preset=large-sq`, or the club's own slide-deck master images.


Dana keeps styled aliases for folders she opens a lot: Desktop (UNC, Phillips Exeter, Investors Title, Pacific Avenue Capital Partners, Alpha Phi, Carolina Capital Advisory Group, Traders At Carolina, IB Vine), `Academics/UNC` and `Academics/CFCC`. (The `Finance Clubs`, `Work History` and `Involvement` aliases were retired in the 2026-12-21 reorg.) Make one with Finder, then give it the same icon (Finder adds the arrow badge):

```
osascript -e 'tell application "Finder" to set a to make new alias file at (POSIX file "<where>" as alias) to (POSIX file "<target folder>" as alias)' -e 'tell application "Finder" to set name of a to "<name>"'
osascript -l JavaScript tools/set_icon.js <out.png> "<where>/<name>"
```

To undo an icon: run `set_icon.js` with the backup PNG.

Notes: JXA calls zero-argument ObjC methods without parentheses (`img.lockFocus`). Renaming a firm folder breaks paths other skills use, so update them in the repo too.

## GoodNotes notebook covers

Every firm folder and UNC course folder also holds a pastel notebook cover PDF (`<Firm> Notebook Cover.pdf`, `MATH383 Notebook Cover.pdf`): 6×8 in, a soft gradient in the nearest color from `Misc./FolderIconBundle/Pastels` (cream for black brands), a white folder-tab outline, the logo in a deep tint of that pastel, then the title right under the logo and a small caps subtitle. Firms with a wordmark skip the title (subtitle "Recruiting Notebook"); courses use the UNC interlock, the catalog title, and "CODE · Term".

1. Export the folder's current icon big: `osascript -l JavaScript tools/get_icon_large.js "<folder>" <icon.png>` (the logo is lifted from the white knockout on the icon).
2. `python3 tools/notebook_cover.py <icon.png> <brand hex> "<title or empty>" "<subtitle>" "<folder>/<name> Notebook Cover.pdf" [TAB TEXT]`

Course titles come from the Master Course List tab of the UNC degree tracker; planned courses not in it come from catalog.unc.edu/courses/<dept>/.
