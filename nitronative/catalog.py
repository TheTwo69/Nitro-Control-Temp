"""Read the owner's three model-specific INIs. Never extract vendor executables."""
import configparser
import re
import zipfile
from pathlib import Path, PurePosixPath

from .io import save_json, user_dir

MODEL = "Nitro AN515-58"
FILES = ("Feature.ini", "HW_Support.ini", "NitroSense.ini")
MAX_INI = 256 * 1024


def parse(raw):
    if len(raw) > MAX_INI:
        raise ValueError("INI demasiado grande")
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read_string(raw.decode(encoding))
    except UnicodeDecodeError:
        cfg.read_string(raw.decode("cp1252"))
    return cfg


def import_catalog(source, model, config=None):
    if model != MODEL:
        raise ValueError("Este port está destinado al Nitro AN515-58")
    source = Path(source)
    if source.is_dir():
        directory = next((p for p in (source, source / model, source / "Plugs" / model)
                          if p.name == model and (p / FILES[0]).is_file()), None)
        if directory is None:
            raise ValueError("Selecciona la carpeta Plugs o la de tu modelo")
        blobs = []
        for name in FILES:
            with (directory / name).open("rb") as stream:
                blobs.append(stream.read(MAX_INI + 1))
    else:
        with zipfile.ZipFile(source) as archive:
            blobs = []
            for name in FILES:
                wanted = ("Plugs", model, name)
                matches = [i for i in archive.infolist()
                           if PurePosixPath(i.filename.replace("\\", "/")).parts[-3:] == wanted]
                if len(matches) != 1 or matches[0].file_size > MAX_INI:
                    raise ValueError(f"Entrada INI ausente, duplicada o demasiado grande: {name}")
                blobs.append(archive.read(matches[0]))
    feature, hw, limits = map(parse, blobs)
    colors = [hw.get("ZoneDefaultColor", f"Zone{i}", fallback="") for i in range(1, 5)]
    zones = hw.get("LightingType", "Type", fallback="") == "1" and all(
        re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors)
    gpu = {}
    for key, ident in limits.items("OC_GPU") if limits.has_section("OC_GPU") else []:
        if not re.fullmatch(r"gpuname\d+", key) or not limits.has_section(ident):
            continue
        match = re.fullmatch(r"PCI\\VEN_(\w{4})&DEV_(\w{4})&SUBSYS_(\w{4})(\w{4})", ident, re.I)
        if match:
            ven, dev, subdev, subven = match.groups()
            pci = ":".join((ven, dev, subven, subdev)).lower()
            gpu[pci] = {mode: [limits.getint(ident, mode), limits.getint(ident, "RAM_" + mode)]
                        for mode in ("Quiet", "Default", "Performance")}
    result = {"model": model, "year": feature.get("YearType", "Year", fallback=None),
              "zones": colors if zones else [], "per_key": hw.getboolean("LightingType", "PerKey", fallback=False),
              "fans": {k: hw.getboolean("FanSupport", k, fallback=False) for k in ("CPU", "GPU", "System")},
              "advanced": [v for k, v in hw.items("AdvanceSetting") if k.startswith("fun")]
              if hw.has_section("AdvanceSetting") else [], "gpu": gpu}
    save_json((config or user_dir()) / "model.json", result)
    return result
