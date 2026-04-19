# DepotKit

A Blender addon to harvest and organise all external assets referenced in your .blend file.

**Location:** Properties → Scene → DepotKit

---

## Features

- **Scans everything** - images, sounds, fonts, linked libraries, Alembic caches, VDB volumes, movie clips, VSE sequences, compositor nodes, point caches, and scripts
- **Category toggles** - choose exactly which asset types to collect
- **Collect** - copies all found assets into a tidy `Assets/Category/` folder structure next to your .blend file
- **Relative re-pathing**- automatically updates all datablocks to `//Assets/Category/file` after collecting
- **Missing file detection** - highlights any referenced files that can't be found on disk
- **Duplicate name detection** - flags files with the same name coming from different source paths
- **Skip existing** - optionally skip files already present in the destination
- **Log file** - writes a timestamped `collect_log.txt` into the Assets folder for a full record of what was copied
- **Open folder** - one-click to open the Assets folder in your OS file browser

---

## Requirements

- Blender 4.2 or newer
- File must be saved before scanning or collecting

---

## Installation

1. Download the latest `.zip` from the [Releases](../../releases) page
2. In Blender: **Edit → Preferences → Add-ons → Install**
3. Select the downloaded `.zip`
4. Enable **DepotKit** in the list

> If upgrading from a previous version, **remove the old addon first** and restart Blender before installing the new one.

---

## Usage

1. Save your `.blend` file
2. Open **Properties → Scene** and expand the **DepotKit** panel
3. Set your **output folder name** (default: `Assets`)
4. Toggle which **categories** you want to collect
5. Click **Scan External Assets** to find everything referenced in the file
6. Review the results — check for any missing or duplicate files
7. Click **Collect Assets** to copy everything into the output folder

---

## Bug Reports

Found a bug? Open an issue on the [Issues](../../issues) page. Please include your Blender version and a short description of what went wrong.

---

## License

GPL-3.0-or-later — see [LICENSE](LICENSE) for details.
