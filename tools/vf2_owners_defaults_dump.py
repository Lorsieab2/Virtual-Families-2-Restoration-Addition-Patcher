"""Press a preset button of the Virtual Families 2 patcher's own window (Owner's Defaults by default) without showing a
window, apply the result to a COPY of a vanilla Virtual Families 2 folder, and dump every setting that was chosen and
written.

The release check compares a built bundle against the repository's GUI with it:

    python tools/vf2_owners_defaults_dump.py --vanilla <read-only vanilla folder> --manifest <bundle manifest.json> \\
        --work <new empty folder>
    python tools/vf2_owners_defaults_dump.py --vanilla <...> --manifest <...> --work <...> \\
        --patcher-dir "<unzipped bundle>\\Virtual Families 2 Fun Patcher Files"
    python tools/vf2_owners_defaults_dump.py ... --preset default         # the Default Patches button instead

How it presses the button: the window class (offline_vf2_patcher_gui.VF2PatcherGUI) is used with its own methods --
the preset (select_owners_default_settings or select_default_settings), the tick rules it runs through
(_bulk_setting_change, _on_setting_toggled, _normalize_setting_selection) and every setter the preset calls
(set_slider_values, set_skin_tone_preference, set_skin_tone_random, set_more_events_replace_percent,
set_upscaling_fit, set_sharp_picture_style, set_sharp_picture_strength). Only the Tk widgets are left out: each patch's checkbox is a plain value that calls the same
trace a Tk BooleanVar calls, and the starting values are the ones load_manifest_settings gives them. Nothing is drawn on
the screen and no window takes the focus. The apply is built the way the Apply button builds it
(build_apply_namespace with the window's values, as start_apply passes them) and run with patcher.apply_manifest.

What it never touches:
- the vanilla folder: it is copied into <work>\\vanilla first, and only the copy is patched (into <work>\\modded);
- the user's saves and settings: USERPROFILE, HOME, APPDATA and LOCALAPPDATA point inside <work> while it runs;
- the patcher's own remembered settings: its local settings file is <work>\\local settings.json.

What it writes: <work>\\dump.json and <work>\\dump.txt (the same, to read), and prints the text:
- the window after the preset: every patch on or off, the eleven Difficulty Slider numbers, Skin Tones' Preferred
  skin tone and Random inheritance, More Events' replacement chance, the Content Filters, the Upscaling tab's Picture
  size and Sharp Full Screen Picture's style and Strength, and Check logs automatically;
- what the apply was given and what it wrote: the enabled patches, the slider numbers, every small settings file in
  the modded folder (.ini, .txt, .json, .cfg under 64 KB, word for word), the Difficulty Sliders' words in the modded
  executable, and every file written with its size and SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".ini", ".txt", ".json", ".cfg"}
IDA_SUFFIXES = {".id0", ".id1", ".id2", ".nam", ".til", ".i64", ".idb"}
PRESETS = {"owners": "select_owners_default_settings", "default": "select_default_settings"}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument("--vanilla", required=True, type=Path, help="a vanilla Virtual Families 2 folder (only read)")
    p.add_argument("--manifest", required=True, type=Path, help="the bundle's manifest.json")
    p.add_argument("--work", required=True, type=Path, help="a new folder for the copy, the modded output and the dump")
    p.add_argument("--patcher-dir", type=Path, default=ROOT / "src",
                   help="the patcher code to use (default: this repository's src; give a bundle's files folder to "
                        "check the bundle)")
    p.add_argument("--preset", choices=sorted(PRESETS), default="owners", help="the preset button to press")
    return p.parse_args(argv)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Value:
    """A checkbox's value: get and set as a Tk BooleanVar, and every set calls the traces (a Tk "write" trace fires
    on every set, changed or not)."""

    def __init__(self, value: bool):
        self._value = bool(value)
        self._traces = []

    def get(self) -> bool:
        return self._value

    def set(self, value) -> None:
        self._value = bool(value)
        for trace in list(self._traces):
            trace()

    def trace_add(self, _mode, callback) -> None:
        self._traces.append(lambda: callback())


class Number(Value):
    """A number's value (a Tk IntVar): the HD Graphics scale, 0, 2 or 4."""

    def __init__(self, value: int):
        super().__init__(False)
        self._value = int(value)

    def set(self, value) -> None:
        self._value = int(value)
        for trace in list(self._traces):
            trace()


class NoWaits:
    """The window's Tk root where it only waits: a Difficulty Slider's Run Log line, which the real window writes once
    the number has settled, is never scheduled here; main() writes it with log_slider_changes after the preset."""

    def after(self, _ms, _callback):
        return None

    def after_cancel(self, _job) -> None:
        pass


def headless_window(gui, patcher, manifest_path: Path, manifest: dict, log: list[str]):
    """The window's state after load_manifest_settings, with no Tk: the same attributes the preset reads and sets."""

    class Headless(gui.VF2PatcherGUI):
        def __init__(self):            # never the real __init__: it builds the Tk window
            pass

        def _append_log(self, text: str) -> None:
            log.append(text.rstrip("\n"))

    w = Headless()
    # as VF2PatcherGUI.__init__ sets them (each read from the local settings file, here a new empty one)
    w.slider_values = gui.load_saved_sliders()
    w.root = NoWaits()                                      # never a Tk window: only its waits
    w._slider_logged = dict(w.slider_values)                # the numbers last written to the Run Log
    w._slider_log_job = None
    w.slider_windows = {}
    w.difficulty_sliders_window = None                      # the Difficulty Sliders page, never opened here
    w.difficulty_slider_rows = []
    w.skin_tone_preference = gui.load_saved_skin_tone_preference()
    w.skin_tone_random_on, w.skin_tone_random_percent = gui.load_saved_skin_tone_random()
    if hasattr(gui, "load_saved_skin_tone_twins"):           # a bundle from before the Twins and triplets sliders has none
        w.skin_tone_twins = gui.load_saved_skin_tone_twins()
    w.content_filters = gui.load_saved_content_filters()
    w.content_filter_window = None
    w.custom_events_window = None
    w.skin_tone_window = None
    if hasattr(gui, "load_saved_upscaling_fit"):            # the Upscaling tab's Picture size
        w.upscaling_fit = gui.load_saved_upscaling_fit()
    else:                                                   # a bundle from before it: the row's bars or stretch
        w.sharp_picture_fit = gui.load_saved_sharp_picture_fit()
    if hasattr(gui, "load_saved_sharp_picture_style"):      # a bundle from before the Upscaling tab has none
        w.sharp_picture_style = gui.load_saved_sharp_picture_style()
    if hasattr(gui, "load_saved_sharp_picture_strength"):   # a bundle from before the Strength slider has none
        w.sharp_picture_strength = gui.load_saved_sharp_picture_strength()
    w.sharp_picture_window = None
    if hasattr(gui, "load_picture_hd"):                    # the Upscaling tab's HD Graphics (a bundle from before it has none)
        w.picture_hd_var = Number(gui.load_picture_hd())
    w.check_logs_var = Value(gui.load_saved_check_logs())
    w.more_events_replace_percent = gui.load_saved_more_events_replace_percent()
    w.more_events_window = None
    if hasattr(gui, "load_saved_custom_events_natural"):   # a bundle from before it has none
        w.custom_natural_var = Value(gui.load_saved_custom_events_natural())
    # as load_manifest_settings sets them
    settings = patcher.manifest_settings(manifest)
    w.settings = settings
    w.loaded_manifest_path = str(manifest_path)
    w.loaded_manifest_data = manifest
    w.setting_prerequisites, w.informational_settings = gui.setting_closure_maps(manifest, settings)
    w.setting_vars = {}
    for setting in settings.values():
        informational = setting.id in w.informational_settings
        w.setting_vars[setting.id] = Value(informational or (setting.default and not setting.blocked))
    for setting_id, var in w.setting_vars.items():
        var.trace_add("write", lambda setting_id=setting_id: w._on_setting_toggled(setting_id))
    w._normalize_setting_selection()
    return w


def slider_words(sliders, exe: Path):
    """The Difficulty Sliders' words in the executable's own section, or None when it has none."""
    try:
        import pefile
    except ImportError:
        return "(pefile is not installed)"
    pe = pefile.PE(str(exe), fast_load=True)
    for section in pe.sections:
        if section.Name.rstrip(b"\0").decode(errors="replace") == sliders.SECTION:
            data = section.get_data()
            return [int.from_bytes(data[i * 4:i * 4 + 4], "little") for i in range(len(sliders.SLIDERS))]
    return None


def main(argv=None) -> int:
    args = parse_args(argv)
    vanilla = args.vanilla.resolve()
    work = args.work.resolve()
    patcher_dir = args.patcher_dir.resolve()
    manifest_path = args.manifest.resolve()
    if not (vanilla / "Virtual Families 2.exe").is_file():
        sys.exit(f"{vanilla} holds no Virtual Families 2.exe")
    if work.exists() and any(work.iterdir()):
        sys.exit(f"{work} is not empty: give a new folder")
    if work == vanilla or vanilla in work.parents or work in vanilla.parents:
        sys.exit("--work must be outside the vanilla folder, and the vanilla folder outside --work")

    copy, modded, home = work / "vanilla", work / "modded", work / "home"
    shutil.copytree(vanilla, copy, ignore=lambda _d, names: [n for n in names if Path(n).suffix.lower() in IDA_SUFFIXES])
    for name in ("Documents", "AppData/Roaming", "AppData/Local"):
        (home / name).mkdir(parents=True)
    os.environ.update(USERPROFILE=str(home), HOME=str(home), APPDATA=str(home / "AppData/Roaming"),
                      LOCALAPPDATA=str(home / "AppData/Local"))

    sys.path.insert(0, str(patcher_dir))
    import offline_vf2_patcher as patcher
    import offline_vf2_patcher_gui as gui
    import vf2_difficulty_sliders as sliders

    local_settings = work / "local settings.json"
    gui.local_settings_path = lambda base_dir=None: local_settings
    manifest = patcher.read_json(manifest_path)
    log: list[str] = []
    window = headless_window(gui, patcher, manifest_path, manifest, log)
    getattr(window, PRESETS[args.preset])()                     # the preset button
    if hasattr(window, "log_slider_changes"):                 # the slider lines the window writes once they settle
        window.log_slider_changes()

    chosen = {
        "patches": {sid: bool(var.get()) for sid, var in sorted(window.setting_vars.items())},
        "sliders": {s.key: window.slider_values.get(s.key, s.default_number) for s in sliders.SLIDERS},
        "skin_tone_preference": window.skin_tone_preference,
        "skin_tone_random_on": window.skin_tone_random_on,
        "skin_tone_random_percent": window.skin_tone_random_percent,
        "skin_tone_twins": list(getattr(window, "skin_tone_twins", ())) or None,
        "more_events_replace_percent": window.more_events_replace_percent,
        "custom_events_natural": bool(window.custom_natural_var.get()) if hasattr(window, "custom_natural_var") else None,
        "content_filters": sorted(window.content_filters),
        "upscaling_fit": getattr(window, "upscaling_fit", None),
        "sharp_picture_fit": getattr(window, "sharp_picture_fit", None),
        "sharp_picture_style": getattr(window, "sharp_picture_style", None),
        "sharp_picture_strength": getattr(window, "sharp_picture_strength", None),
        "sharp_picture_hd": window.picture_hd() if hasattr(window, "picture_hd_var") else None,
        "check_logs_automatically": bool(window.check_logs_var.get()),
    }
    # the Apply button (start_apply's build_apply_namespace call, value for value)
    selected = {sid for sid, var in window.setting_vars.items() if var.get()}
    twins = {"skin_tone_twins": window.skin_tone_twins} if hasattr(window, "skin_tone_twins") else {}
    if hasattr(window, "sharp_picture_style"):
        twins["sharp_picture_style"] = window.sharp_picture_style
    if hasattr(window, "sharp_picture_strength"):
        twins["sharp_picture_strength"] = window.sharp_picture_strength
    if hasattr(window, "picture_hd_var"):
        twins["sharp_picture_hd"] = window.picture_hd()
    if hasattr(window, "custom_natural_var"):
        twins["custom_events_natural"] = bool(window.custom_natural_var.get())
    if hasattr(window, "upscaling_build"):                  # the Upscaling tab: the patches, style and fit it hands on
        selected, twins["sharp_picture_style"], picture_fit = window.upscaling_build(selected)
    else:
        picture_fit = window.sharp_picture_fit
    apply_args = gui.build_apply_namespace(
        game_dir=str(copy), manifest=str(manifest_path), output_dir=str(modded), output_parent_dir="",
        backup_dir=str(work / "backups"), log=str(work / "apply log.json"), dry_run=False,
        settings=window.settings, selected_settings=selected, slider_values=window.slider_values,
        skin_tone_preference=window.skin_tone_preference,
        skin_tone_random_inheritance=window.skin_tone_random_percent if window.skin_tone_random_on else 0,
        content_filters=window.content_filters, sharp_picture_fit=picture_fit,
        check_logs_automatically=window.check_logs_var.get(),
        more_events_replace_percent=window.more_events_replace_percent, **twins,
    )
    patcher.apply_manifest(apply_args)
    summary = getattr(apply_args, "last_apply_summary", None)
    if not summary:
        sys.exit("the apply did not run")

    exe = modded / summary["modded_exe_name"]
    files = sorted(p for p in modded.rglob("*") if p.is_file())
    text_files = {}
    for p in files:
        if (p.suffix.lower() in TEXT_SUFFIXES and p.stat().st_size < 65536
                and "Unicode Text" not in p.relative_to(modded).parts):    # font licences and tables, not settings
            vanilla_twin = copy / p.relative_to(modded)
            if vanilla_twin.is_file() and vanilla_twin.read_bytes() == p.read_bytes():
                continue                                        # the game's own file, unchanged
            text_files[str(p.relative_to(modded))] = p.read_text(encoding="utf-8", errors="replace")
    namespace = {k: v for k, v in vars(apply_args).items()
                 if k in ("enable", "slider_values", "skin_tone_preference", "skin_tone_random_inheritance",
                          "skin_tone_twins", "content_filters", "sharp_picture_fit", "sharp_picture_style",
                          "sharp_picture_strength", "check_logs_automatically",
                          "more_events_replace_percent", "custom_events_natural")}
    dump = {
        "preset": args.preset,
        "patcher_dir": str(patcher_dir),
        "manifest": str(manifest_path),
        "manifest_sha256": sha256(manifest_path),
        "window_after_preset": chosen,
        "apply_namespace": namespace,
        "enabled_settings": summary.get("enabled_settings"),
        "slider_multipliers": summary.get("slider_multipliers"),
        "modded_exe": exe.name,
        "slider_words": slider_words(sliders, exe) if exe.is_file() else None,
        "companion_dlls": sorted(str(p.relative_to(modded)) for p in files
                                 if p.suffix.lower() == ".dll" and p.name.lower().startswith("vf2")),
        "settings_files": text_files,
        "window_log": log,
    }
    (work / "dump.json").write_text(json.dumps(dump, indent=1, ensure_ascii=False, default=str) + "\n",
                                    encoding="utf-8")

    lines = [f"{args.preset} preset through the GUI's own code ({patcher_dir})",
             f"manifest {manifest_path} sha256 {dump['manifest_sha256']}", "", "== Patches (the window after the preset)"]
    lines += [f"  {'ON ' if on else 'off'} {sid}" for sid, on in chosen["patches"].items()]
    lines += ["", "== Settings windows"]
    lines += [f"  slider {k} = {v}" for k, v in chosen["sliders"].items()]
    lines += [f"  {k} = {chosen[k]}" for k in chosen if k not in ("patches", "sliders")]
    lines += ["", f"== Modded executable {exe.name}", f"  Difficulty Slider words: {dump['slider_words']}",
              "", "== Companion DLLs"] + [f"  {d}" for d in dump["companion_dlls"]]
    for name, body in text_files.items():
        lines += ["", f"== {name}", body.rstrip("\n")]
    text = "\n".join(lines) + "\n"
    (work / "dump.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
