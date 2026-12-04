---
name: folder-icons
description: Give a folder a custom Finder icon in Dana's house style, a macOS folder tinted the firm's brand color with a white serif monogram (Didot), all the same size and position. Use when Dana makes a new firm folder, says "add an icon to <folder>", "make the folder icon match the brand", "fix the folder icons", or runs /folder-icons.
---

# Folder icons

House style: every firm folder in `<career_root>/Firms/` uses the same macOS folder shape, filled with the firm's brand color, with a white Didot monogram centered on the face (e.g. Lazard = black + "L", Wells Fargo = red + "WF", Goldman Sachs = light blue + "GS"). No logos, wordmarks or badges; Dana wants every folder to match.

## Steps

1. Pick the brand color (hex) and monogram (1–4 letters). Check `firms.tsv` first. For a new firm, take the color from the firm's logo (e.g. `https://www.google.com/s2/favicons?domain=<domain>&sz=256`, then sample the main color) and add a row to `firms.tsv`. If the brand color is black, use `1f1f1f`.
2. Back up the current icon (once per folder):
   `osascript -l JavaScript tools/get_icon.js "<folder>" "<iCloud>/Misc./Folder Icon Backups/<name> - original.png"`
3. Make the icon. The last-but-one arg is any plain folder (its icon is the base shape); `mono` sets the fixed monogram size:
   `osascript -l JavaScript tools/make_icon.js none <hex> text <out.png> "<monogram>" <plain folder> mono`
4. Apply it: `osascript -l JavaScript tools/set_icon.js <out.png> "<folder>"` (prints `set`).
5. Show Dana the PNG before applying to many folders at once.

To undo: run `set_icon.js` with the backup PNG.

Notes: JXA calls zero-argument ObjC methods without parentheses (`img.lockFocus`). Folder names never change, so paths used by other skills keep working.
