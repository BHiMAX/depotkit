bl_info = {
    "name": "DepotKit",
    "author": "BHiMAX",
    "version": (2, 0, 1),
    "blender": (4, 2, 0),
    "location": "Properties > Scene > DepotKit",
    "description": "Harvest & organise all external assets referenced in your .blend file",
    "tracker_url": "https://github.com/BHiMAX/depotkit/issues",
    "category": "Scene",
}

import bpy
import os
import shutil
from pathlib import Path


# ═════════════════════════════════════════════════════════════════════════════
#  ASSET CATEGORY DEFINITIONS
# ═════════════════════════════════════════════════════════════════════════════

ASSET_CATEGORIES = {
    "Textures": {
        "extensions": {
            ".png", ".jpg", ".jpeg", ".tga", ".tiff", ".tif",
            ".bmp", ".exr", ".hdr", ".webp", ".psd", ".dpx",
            ".cin", ".jp2", ".j2c", ".sgi", ".rgb", ".rgba",
        },
        "icon": "IMAGE_DATA",
        "prop": "collect_textures",
    },
    "Alembic": {
        "extensions": {".abc"},
        "icon": "MESH_DATA",
        "prop": "collect_alembic",
    },
    "VDB": {
        "extensions": {".vdb"},
        "icon": "VOLUME_DATA",
        "prop": "collect_vdb",
    },
    "Movies": {
        "extensions": {
            ".mp4", ".mov", ".avi", ".mkv", ".webm",
            ".mpg", ".mpeg", ".flv", ".wmv", ".mxf",
            ".r3d", ".braw",
        },
        "icon": "SEQUENCE",
        "prop": "collect_movies",
    },
    "Audio": {
        "extensions": {
            ".wav", ".mp3", ".ogg", ".flac", ".aac",
            ".aiff", ".m4a", ".wma", ".opus",
        },
        "icon": "SOUND",
        "prop": "collect_audio",
    },
    "Fonts": {
        "extensions": {".ttf", ".otf", ".woff", ".woff2"},
        "icon": "FONT_DATA",
        "prop": "collect_fonts",
    },
    "Libraries": {
        "extensions": {".blend"},
        "icon": "LINK_BLEND",
        "prop": "collect_libraries",
    },
    "PointCache": {
        "extensions": {".pc2", ".bphys", ".ptc"},
        "icon": "PARTICLES",
        "prop": "collect_pointcache",
    },
    "Scripts": {
        "extensions": {".py"},
        "icon": "SCRIPT",
        "prop": "collect_scripts",
    },
    "Other": {
        "extensions": set(),
        "icon": "FILE_BLANK",
        "prop": "collect_other",
    },
}

CATEGORY_NAMES = list(ASSET_CATEGORIES.keys())


# ═════════════════════════════════════════════════════════════════════════════
#  CORE SCAN ENGINE
# ═════════════════════════════════════════════════════════════════════════════

def categorise_file(filepath):
    ext = Path(filepath).suffix.lower()
    for category, info in ASSET_CATEGORIES.items():
        if ext in info["extensions"]:
            return category
    return "Other"


def safe_abspath(raw):
    try:
        if not raw:
            return ""
        return os.path.normpath(bpy.path.abspath(raw))
    except Exception:
        return ""


def collect_all_external_paths():
    """
    Scan every datablock and return:
        found   : dict  abs_path -> {"label": str, "category": str}
        missing : list  of {"raw": str, "label": str}
    Every block is wrapped in try/except — a bad datablock never crashes the scan.
    """
    found   = {}   # abs_path -> dict
    missing = []   # list of dicts

    def add(raw_path, label):
        abs_path = safe_abspath(raw_path)
        if not abs_path:
            return
        if os.path.isfile(abs_path):
            if abs_path not in found:
                found[abs_path] = {
                    "label":    label,
                    "category": categorise_file(abs_path),
                    "filename": os.path.basename(abs_path),
                }
        else:
            # Referenced but missing on disk
            missing.append({"raw": raw_path, "label": label})

    # ── Images ───────────────────────────────────────────────────────────────
    try:
        for img in bpy.data.images:
            try:
                if img.source in {"FILE", "SEQUENCE", "MOVIE"} and img.filepath:
                    add(img.filepath, "Image: " + img.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Sounds ───────────────────────────────────────────────────────────────
    try:
        for snd in bpy.data.sounds:
            try:
                add(snd.filepath, "Sound: " + snd.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Linked libraries ─────────────────────────────────────────────────────
    try:
        for lib in bpy.data.libraries:
            try:
                add(lib.filepath, "Library: " + lib.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Cache files (Alembic wrappers) ───────────────────────────────────────
    try:
        for cf in bpy.data.cache_files:
            try:
                add(cf.filepath, "CacheFile: " + cf.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Fonts ────────────────────────────────────────────────────────────────
    try:
        for font in bpy.data.fonts:
            try:
                fp = getattr(font, "filepath", "")
                if fp and fp not in {"<builtin>", ""}:
                    add(fp, "Font: " + font.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Movie clips ──────────────────────────────────────────────────────────
    try:
        for clip in bpy.data.movieclips:
            try:
                add(clip.filepath, "MovieClip: " + clip.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── Objects: modifiers + Volume datablocks ────────────────────────────────
    try:
        for obj in bpy.data.objects:
            try:
                for mod in obj.modifiers:
                    try:
                        if mod.type == "MESH_SEQUENCE_CACHE":
                            cf = getattr(mod, "cache_file", None)
                            if cf:
                                fp = getattr(cf, "filepath", "")
                                if fp:
                                    add(fp, "Alembic modifier: " + obj.name + "/" + mod.name)
                    except Exception:
                        pass
                if obj.type == "VOLUME":
                    fp = getattr(obj.data, "filepath", "")
                    if fp:
                        add(fp, "Volume: " + obj.name)
            except Exception:
                pass
    except Exception:
        pass

    # ── VSE sequences ────────────────────────────────────────────────────────
    def recurse_strips(strips):
        try:
            for s in strips:
                try:
                    yield s
                    if getattr(s, "type", "") == "META":
                        sub = getattr(s, "sequences", None)
                        if sub:
                            yield from recurse_strips(sub)
                except Exception:
                    pass
        except Exception:
            pass

    def get_vse_strips(se):
        for attr in ("sequences_all", "sequences"):
            col = getattr(se, attr, None)
            if col is not None:
                return recurse_strips(col)
        return iter([])

    try:
        for scene in bpy.data.scenes:
            try:
                se = getattr(scene, "sequence_editor", None)
                if not se:
                    continue
                for seq in get_vse_strips(se):
                    try:
                        fp = getattr(seq, "filepath", "")
                        if fp:
                            add(fp, "VSE Seq: " + seq.name)
                        directory = getattr(seq, "directory", "")
                        if directory:
                            for elem in getattr(seq, "elements", []):
                                try:
                                    fn = getattr(elem, "filename", "")
                                    if fn:
                                        add(os.path.join(directory, fn),
                                            "VSE ImgSeq: " + seq.name)
                                except Exception:
                                    pass
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass

    # ── Node trees: Materials, Worlds, Compositor ─────────────────────────────
    def walk_nodes(node_tree, label):
        if node_tree is None:
            return
        try:
            for node in node_tree.nodes:
                try:
                    img = getattr(node, "image", None)
                    if img:
                        fp = getattr(img, "filepath", "")
                        if fp:
                            add(fp, label + " node: " + node.name)
                    if node.type == "GROUP":
                        sub_tree = getattr(node, "node_tree", None)
                        if sub_tree:
                            walk_nodes(sub_tree, label)
                except Exception:
                    pass
        except Exception:
            pass

    try:
        for mat in bpy.data.materials:
            try:
                walk_nodes(getattr(mat, "node_tree", None), "Material: " + mat.name)
            except Exception:
                pass
    except Exception:
        pass

    try:
        for wrld in bpy.data.worlds:
            try:
                walk_nodes(getattr(wrld, "node_tree", None), "World: " + wrld.name)
            except Exception:
                pass
    except Exception:
        pass

    try:
        for scene in bpy.data.scenes:
            try:
                tree = getattr(scene, "node_tree", None)
                if tree is not None:
                    walk_nodes(tree, "Compositor: " + scene.name)
            except Exception:
                pass
    except Exception:
        pass

    return found, missing


def build_report(found):
    """Group found assets by category."""
    report = {cat: [] for cat in ASSET_CATEGORIES}
    for abs_path, info in found.items():
        report[info["category"]].append((abs_path, info))
    return report


def find_duplicates(found):
    """
    Return a dict: filename -> [abs_path, abs_path, ...]
    for any filename that appears more than once across different source paths.
    """
    from collections import defaultdict
    name_map = defaultdict(list)
    for abs_path, info in found.items():
        name_map[info["filename"]].append(abs_path)
    return {name: paths for name, paths in name_map.items() if len(paths) > 1}


# ═════════════════════════════════════════════════════════════════════════════
#  OPERATORS
# ═════════════════════════════════════════════════════════════════════════════

class DK_OT_ScanAssets(bpy.types.Operator):
    """Scan the .blend file for all external asset references"""
    bl_idname  = "depotkit.scan"
    bl_label   = "Scan External Assets"
    bl_options = {"REGISTER"}

    def execute(self, context):
        ac = context.scene.depotkit

        if not bpy.data.is_saved:
            self.report({"ERROR"}, "Please save the .blend file first.")
            return {"CANCELLED"}

        found, missing = collect_all_external_paths()
        report = build_report(found)
        dupes  = find_duplicates(found)

        # ── Store counts ─────────────────────────────────────────────────────
        ac.scan_done         = True
        ac.total_assets      = len(found)
        ac.total_missing     = len(missing)
        ac.total_duplicates  = len(dupes)
        ac.count_textures    = len(report["Textures"])
        ac.count_alembic     = len(report["Alembic"])
        ac.count_vdb         = len(report["VDB"])
        ac.count_movies      = len(report["Movies"])
        ac.count_audio       = len(report["Audio"])
        ac.count_fonts       = len(report["Fonts"])
        ac.count_libraries   = len(report["Libraries"])
        ac.count_pointcache  = len(report["PointCache"])
        ac.count_scripts     = len(report["Scripts"])
        ac.count_other       = len(report["Other"])
        ac.last_run_summary  = ""

        # ── Cache for Collect step ────────────────────────────────────────────
        context.scene["_ac_found"]   = [
            (p, info["label"], info["category"]) for p, info in found.items()
        ]
        context.scene["_ac_missing"] = [
            (m["raw"], m["label"]) for m in missing
        ]
        context.scene["_ac_dupes"] = [
            (name, paths) for name, paths in dupes.items()
        ]

        msg = "Found %d asset(s)" % len(found)
        if missing:
            msg += ", %d missing" % len(missing)
        if dupes:
            msg += ", %d duplicate name(s)" % len(dupes)
        self.report({"INFO"}, msg + ".")
        return {"FINISHED"}


class DK_OT_CollectAssets(bpy.types.Operator):
    """Copy selected asset categories into the Assets folder"""
    bl_idname  = "depotkit.collect"
    bl_label   = "Collect Assets"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        ac    = scene.depotkit

        if not bpy.data.is_saved:
            self.report({"ERROR"}, "Please save the .blend file first.")
            return {"CANCELLED"}

        if "_ac_found" not in scene:
            self.report({"WARNING"}, "Run Scan first.")
            return {"CANCELLED"}

        # Build set of enabled categories
        enabled_cats = set()
        for cat, info in ASSET_CATEGORIES.items():
            prop = info.get("prop", "")
            if prop and getattr(ac, prop, True):
                enabled_cats.add(cat)

        blend_dir   = Path(bpy.path.abspath("//"))
        assets_root = blend_dir / ac.output_folder_name

        raw_data = scene["_ac_found"]
        total    = len([r for r in raw_data if r[2] in enabled_cats])

        copied   = 0
        skipped  = 0
        errors   = 0
        log_lines = ["Asset Collector Pro — Collect Log", "=" * 60]

        wm = context.window_manager
        wm.progress_begin(0, max(total, 1))
        progress_i = 0

        for abs_path, label, category in raw_data:
            abs_path = str(abs_path)

            # Skip categories the user didn't select
            if category not in enabled_cats:
                continue

            progress_i += 1
            wm.progress_update(progress_i)

            if not os.path.isfile(abs_path):
                log_lines.append("[MISSING] %s  (%s)" % (abs_path, label))
                skipped += 1
                continue

            dest_dir = assets_root / category
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                log_lines.append("[ERROR] mkdir %s : %s" % (dest_dir, e))
                errors += 1
                continue

            dest_file = dest_dir / Path(abs_path).name

            if dest_file.exists():
                if ac.skip_existing:
                    log_lines.append("[SKIP]  %s" % abs_path)
                    skipped += 1
                    continue
                else:
                    stem, suffix = dest_file.stem, dest_file.suffix
                    counter = 1
                    while dest_file.exists():
                        dest_file = dest_dir / ("%s_%03d%s" % (stem, counter, suffix))
                        counter  += 1

            try:
                shutil.copy2(abs_path, dest_file)
                log_lines.append("[OK]  %s  ->  %s" % (abs_path, dest_file))
                copied += 1
            except Exception as e:
                log_lines.append("[ERROR] %s : %s" % (abs_path, e))
                errors += 1

        wm.progress_end()

        # ── Relative re-path ─────────────────────────────────────────────────
        if ac.use_relative_paths:
            self._repath_relative(assets_root, enabled_cats, log_lines)

        # ── Write log ────────────────────────────────────────────────────────
        if ac.write_log:
            try:
                assets_root.mkdir(parents=True, exist_ok=True)
                import datetime
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                log_path = assets_root / ("collect_log_%s.txt" % ts)
                log_path.write_text("\n".join(log_lines), encoding="utf-8")
            except Exception:
                pass

        ac.last_run_summary = (
            "Copied: %d  |  Skipped: %d  |  Errors: %d" % (copied, skipped, errors)
        )
        self.report(
            {"INFO"},
            "Done — %d copied, %d skipped, %d errors." % (copied, skipped, errors),
        )
        return {"FINISHED"}

    def _repath_relative(self, assets_root, enabled_cats, log_lines):
        """Re-path datablocks to //Assets/Category/filename style."""
        blend_dir = Path(bpy.path.abspath("//"))

        def make_relative(abs_path):
            try:
                p = Path(abs_path)
                cat = categorise_file(abs_path)
                if cat not in enabled_cats:
                    return None
                candidate = assets_root / cat / p.name
                if not candidate.is_file():
                    return None
                rel = "//" + str(candidate.relative_to(blend_dir)).replace("\\", "/")
                return rel
            except Exception:
                return None

        def repath(obj, attr):
            try:
                raw = getattr(obj, attr, "")
                if not raw:
                    return
                abs_p = safe_abspath(raw)
                rel   = make_relative(abs_p)
                if rel:
                    setattr(obj, attr, rel)
                    log_lines.append("[REPATH] %s -> %s" % (raw, rel))
            except Exception:
                pass

        for img in bpy.data.images:
            repath(img, "filepath")
        for snd in bpy.data.sounds:
            repath(snd, "filepath")
        for lib in bpy.data.libraries:
            repath(lib, "filepath")
        for cf in bpy.data.cache_files:
            repath(cf, "filepath")
        for clip in bpy.data.movieclips:
            repath(clip, "filepath")
        for font in bpy.data.fonts:
            fp = getattr(font, "filepath", "")
            if fp and fp not in {"<builtin>", ""}:
                repath(font, "filepath")
        for obj in bpy.data.objects:
            try:
                if obj.type == "VOLUME":
                    repath(obj.data, "filepath")
            except Exception:
                pass


class DK_OT_OpenFolder(bpy.types.Operator):
    """Open the Assets folder in the OS file browser"""
    bl_idname = "depotkit.open_folder"
    bl_label  = "Open Assets Folder"

    def execute(self, context):
        ac     = context.scene.depotkit
        folder = Path(bpy.path.abspath("//")) / ac.output_folder_name
        folder.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.path_open(filepath=str(folder))
        return {"FINISHED"}


class DK_OT_ClearScan(bpy.types.Operator):
    """Clear scan results and reset the panel"""
    bl_idname = "depotkit.clear_scan"
    bl_label  = "Clear"

    def execute(self, context):
        ac = context.scene.depotkit
        ac.scan_done        = False
        ac.total_assets     = 0
        ac.total_missing    = 0
        ac.total_duplicates = 0
        ac.last_run_summary = ""
        ac.show_asset_list  = False
        ac.show_missing     = False
        ac.show_duplicates  = False
        for attr in (
            "count_textures", "count_alembic", "count_vdb", "count_movies",
            "count_audio", "count_fonts", "count_libraries",
            "count_pointcache", "count_scripts", "count_other",
        ):
            setattr(ac, attr, 0)
        for key in ("_ac_found", "_ac_missing", "_ac_dupes"):
            if key in context.scene:
                del context.scene[key]
        return {"FINISHED"}


class DK_OT_SelectAllCategories(bpy.types.Operator):
    """Enable all category toggles"""
    bl_idname = "depotkit.select_all_cats"
    bl_label  = "All"

    def execute(self, context):
        ac = context.scene.depotkit
        for info in ASSET_CATEGORIES.values():
            prop = info.get("prop", "")
            if prop:
                setattr(ac, prop, True)
        return {"FINISHED"}


class DK_OT_SelectNoneCategories(bpy.types.Operator):
    """Disable all category toggles"""
    bl_idname = "depotkit.select_none_cats"
    bl_label  = "None"

    def execute(self, context):
        ac = context.scene.depotkit
        for info in ASSET_CATEGORIES.values():
            prop = info.get("prop", "")
            if prop:
                setattr(ac, prop, False)
        return {"FINISHED"}


# ═════════════════════════════════════════════════════════════════════════════
#  PROPERTY GROUP
# ═════════════════════════════════════════════════════════════════════════════

class DepotKitProps(bpy.types.PropertyGroup):

    # ── Settings ─────────────────────────────────────────────────────────────
    output_folder_name: bpy.props.StringProperty(
        name="Folder Name",
        default="Assets",
        description="Root folder created next to the .blend file",
    )
    skip_existing: bpy.props.BoolProperty(
        name="Skip Existing Files",
        default=True,
        description="Do not overwrite files already present in the destination",
    )
    use_relative_paths: bpy.props.BoolProperty(
        name="Use Relative Paths",
        default=True,
        description="Re-path all datablocks to //Assets/Category/file after collecting",
    )
    write_log: bpy.props.BoolProperty(
        name="Write Log File",
        default=True,
        description="Save a timestamped collect_log.txt inside the Assets folder",
    )

    # ── Category toggles ─────────────────────────────────────────────────────
    collect_textures:  bpy.props.BoolProperty(name="Textures",   default=True)
    collect_alembic:   bpy.props.BoolProperty(name="Alembic",    default=True)
    collect_vdb:       bpy.props.BoolProperty(name="VDB",        default=True)
    collect_movies:    bpy.props.BoolProperty(name="Movies",     default=True)
    collect_audio:     bpy.props.BoolProperty(name="Audio",      default=True)
    collect_fonts:     bpy.props.BoolProperty(name="Fonts",      default=True)
    collect_libraries: bpy.props.BoolProperty(name="Libraries",  default=True)
    collect_pointcache:bpy.props.BoolProperty(name="PointCache", default=True)
    collect_scripts:   bpy.props.BoolProperty(name="Scripts",    default=True)
    collect_other:     bpy.props.BoolProperty(name="Other",      default=True)

    # ── Scan result counters ──────────────────────────────────────────────────
    scan_done:         bpy.props.BoolProperty(default=False)
    total_assets:      bpy.props.IntProperty(default=0)
    total_missing:     bpy.props.IntProperty(default=0)
    total_duplicates:  bpy.props.IntProperty(default=0)
    count_textures:    bpy.props.IntProperty(default=0)
    count_alembic:     bpy.props.IntProperty(default=0)
    count_vdb:         bpy.props.IntProperty(default=0)
    count_movies:      bpy.props.IntProperty(default=0)
    count_audio:       bpy.props.IntProperty(default=0)
    count_fonts:       bpy.props.IntProperty(default=0)
    count_libraries:   bpy.props.IntProperty(default=0)
    count_pointcache:  bpy.props.IntProperty(default=0)
    count_scripts:     bpy.props.IntProperty(default=0)
    count_other:       bpy.props.IntProperty(default=0)
    last_run_summary:  bpy.props.StringProperty(default="")

    # ── UI expand toggles ─────────────────────────────────────────────────────
    show_settings:    bpy.props.BoolProperty(name="Settings",    default=True)
    show_categories:  bpy.props.BoolProperty(name="Categories",  default=True)
    show_asset_list:  bpy.props.BoolProperty(name="Asset List",  default=False)
    show_missing:     bpy.props.BoolProperty(name="Missing",     default=True)
    show_duplicates:  bpy.props.BoolProperty(name="Duplicates",  default=True)


# ═════════════════════════════════════════════════════════════════════════════
#  SHARED DRAW FUNCTION  (used by both panels)
# ═════════════════════════════════════════════════════════════════════════════

def draw_depotkit_panel(layout, context):
    ac       = context.scene.depotkit
    scene    = context.scene
    is_saved = bpy.data.is_saved

    # ── File Status Bar ───────────────────────────────────────────────────────
    status_box = layout.box()
    status_row = status_box.row(align=True)
    if is_saved:
        status_row.label(
            text=os.path.basename(bpy.data.filepath),
            icon="FILE_BLEND",
        )
        status_row.label(text=os.path.dirname(bpy.data.filepath))
    else:
        status_row.label(text="Save the file first!", icon="ERROR")

    layout.separator(factor=0.5)

    # ── Settings ─────────────────────────────────────────────────────────────
    settings_box = layout.box()
    settings_header = settings_box.row(align=True)
    settings_header.prop(
        ac, "show_settings",
        icon="TRIA_DOWN" if ac.show_settings else "TRIA_RIGHT",
        icon_only=True, emboss=False,
    )
    settings_header.label(text="Settings", icon="PREFERENCES")

    if ac.show_settings:
        col = settings_box.column(align=True)
        col.prop(ac, "output_folder_name", icon="FILE_FOLDER")

        col.separator(factor=0.5)
        grid = settings_box.column(align=True)
        row = grid.row(align=True)
        row.prop(ac, "skip_existing",     toggle=True, icon="CHECKMARK")
        row.prop(ac, "use_relative_paths", toggle=True, icon="LINKED")
        row2 = grid.row(align=True)
        row2.prop(ac, "write_log", toggle=True, icon="TEXT")

    layout.separator(factor=0.5)

    # ── Category Toggles ─────────────────────────────────────────────────────
    cat_box = layout.box()
    cat_header = cat_box.row(align=True)
    cat_header.prop(
        ac, "show_categories",
        icon="TRIA_DOWN" if ac.show_categories else "TRIA_RIGHT",
        icon_only=True, emboss=False,
    )
    cat_header.label(text="Collect Categories", icon="FILTER")
    sel_row = cat_header
    sel_row.operator("depotkit.select_all_cats",  text="All")
    sel_row.operator("depotkit.select_none_cats", text="None")

    if ac.show_categories:
        ROWS = [
            ("collect_textures",   "Textures",   "IMAGE_DATA"),
            ("collect_alembic",    "Alembic",    "MESH_DATA"),
            ("collect_vdb",        "VDB",        "VOLUME_DATA"),
            ("collect_movies",     "Movies",     "SEQUENCE"),
            ("collect_audio",      "Audio",      "SOUND"),
            ("collect_fonts",      "Fonts",      "FONT_DATA"),
            ("collect_libraries",  "Libraries",  "LINK_BLEND"),
            ("collect_pointcache", "PointCache", "PARTICLES"),
            ("collect_scripts",    "Scripts",    "SCRIPT"),
            ("collect_other",      "Other",      "FILE_BLANK"),
        ]
        col  = cat_box.column(align=True)
        # 2-column grid
        pairs = [ROWS[i:i+2] for i in range(0, len(ROWS), 2)]
        for pair in pairs:
            row = col.row(align=True)
            for prop_name, label, icon in pair:
                sub = row.row(align=True)
                sub.prop(ac, prop_name, text=label, icon=icon, toggle=True)

    layout.separator(factor=0.5)

    # ── Scan Button ───────────────────────────────────────────────────────────
    scan_row = layout.row(align=True)
    scan_row.scale_y = 1.5
    scan_row.operator(
        "depotkit.scan",
        icon="VIEWZOOM",
        text="Scan External Assets",
    )
    if ac.scan_done:
        scan_row.operator("depotkit.clear_scan", icon="X", text="")

    # ── Scan Results ─────────────────────────────────────────────────────────
    if ac.scan_done:
        layout.separator(factor=0.3)

        # ── Asset List Viewer ─────────────────────────────────────────────────
        list_box    = layout.box()
        list_header = list_box.row(align=True)
        list_header.prop(
            ac, "show_asset_list",
            icon="TRIA_DOWN" if ac.show_asset_list else "TRIA_RIGHT",
            icon_only=True, emboss=False,
        )
        # Show missing / duplicate alerts in header
        hdr_txt = "Asset List (%d)" % ac.total_assets
        list_header.label(text=hdr_txt, icon="OUTLINER")
        if ac.total_missing > 0:
            list_header.alert = True
            list_header.label(text="%d missing" % ac.total_missing, icon="ERROR")
        if ac.total_duplicates > 0:
            list_header.alert = True
            list_header.label(text="%d dupes" % ac.total_duplicates, icon="DUPLICATE")

        if ac.show_asset_list and "_ac_found" in scene:
            col = list_box.column(align=True)
            enabled_cats = set()
            for cat, info in ASSET_CATEGORIES.items():
                prop = info.get("prop", "")
                if prop and getattr(ac, prop, True):
                    enabled_cats.add(cat)

            current_cat = None
            for abs_path, label, category in scene["_ac_found"]:
                if category not in enabled_cats:
                    continue
                if category != current_cat:
                    current_cat = category
                    col.separator(factor=0.3)
                    hdr = col.row()
                    hdr.label(
                        text=category,
                        icon=ASSET_CATEGORIES[category]["icon"],
                    )
                r = col.row()
                r.scale_y = 0.8
                fname = os.path.basename(str(abs_path))
                r.label(text="    " + fname, icon="DOT")

        # ── Missing Files ─────────────────────────────────────────────────────
        if ac.total_missing > 0 and "_ac_missing" in scene:
            miss_box    = layout.box()
            miss_header = miss_box.row(align=True)
            miss_header.alert = True
            miss_header.prop(
                ac, "show_missing",
                icon="TRIA_DOWN" if ac.show_missing else "TRIA_RIGHT",
                icon_only=True, emboss=False,
            )
            miss_header.label(
                text="Missing Files (%d)" % ac.total_missing,
                icon="ERROR",
            )
            if ac.show_missing:
                col = miss_box.column(align=True)
                for raw_path, label in scene["_ac_missing"]:
                    r = col.row()
                    r.scale_y = 0.75
                    r.alert   = True
                    r.label(text=os.path.basename(str(raw_path)), icon="UNLINKED")
                    r2 = col.row()
                    r2.scale_y = 0.65
                    r2.label(text="    " + str(raw_path))

        # ── Duplicates ────────────────────────────────────────────────────────
        if ac.total_duplicates > 0 and "_ac_dupes" in scene:
            dup_box    = layout.box()
            dup_header = dup_box.row(align=True)
            dup_header.alert = True
            dup_header.prop(
                ac, "show_duplicates",
                icon="TRIA_DOWN" if ac.show_duplicates else "TRIA_RIGHT",
                icon_only=True, emboss=False,
            )
            dup_header.label(
                text="Duplicate Names (%d)" % ac.total_duplicates,
                icon="DUPLICATE",
            )
            if ac.show_duplicates:
                col = dup_box.column(align=True)
                for filename, paths in scene["_ac_dupes"]:
                    r = col.row()
                    r.alert = True
                    r.label(text=str(filename), icon="ERROR")
                    for p in paths:
                        r2 = col.row()
                        r2.scale_y = 0.7
                        r2.label(text="    " + str(p), icon="DOT")
                    col.separator(factor=0.2)

        # ── Collect Button ────────────────────────────────────────────────────
        layout.separator(factor=0.5)
        collect_col = layout.column(align=True)
        collect_col.scale_y = 1.7
        collect_col.operator(
            "depotkit.collect",
            icon="PACKAGE",
            text="Collect  %d  Asset(s)" % ac.total_assets,
        )

    # ── Last Run Summary ──────────────────────────────────────────────────────
    if ac.last_run_summary:
        layout.separator(factor=0.3)
        done_box = layout.box()
        done_col = done_box.column(align=True)
        done_col.label(text=ac.last_run_summary, icon="CHECKMARK")
        open_row = done_col.row(align=True)
        open_row.scale_y = 1.3
        open_row.operator(
            "depotkit.open_folder",
            icon="FILE_FOLDER",
            text="Open Assets Folder",
        )

    layout.separator(factor=0.5)


# ═════════════════════════════════════════════════════════════════════════════
#  PROPERTIES PANEL  (Scene tab)
# ═════════════════════════════════════════════════════════════════════════════

class DEPOTKIT_PT_PropertiesPanel(bpy.types.Panel):
    bl_label       = "DepotKit"
    bl_idname      = "DEPOTKIT_PT_properties_panel"
    bl_space_type  = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context     = "scene"

    def draw_header(self, context):
        self.layout.label(text="", icon="PACKAGE")

    def draw(self, context):
        draw_depotkit_panel(self.layout, context)


# ═════════════════════════════════════════════════════════════════════════════
#  REGISTER / UNREGISTER
# ═════════════════════════════════════════════════════════════════════════════

CLASSES = [
    DepotKitProps,
    DK_OT_ScanAssets,
    DK_OT_CollectAssets,
    DK_OT_OpenFolder,
    DK_OT_ClearScan,
    DK_OT_SelectAllCategories,
    DK_OT_SelectNoneCategories,
    DEPOTKIT_PT_PropertiesPanel,
]


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.depotkit = bpy.props.PointerProperty(
        type=DepotKitProps
    )


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.depotkit


if __name__ == "__main__":
    register()
