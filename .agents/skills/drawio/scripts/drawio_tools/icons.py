"""Search draw.io identifiers offline, or use explicitly downloaded vendor packs."""

from __future__ import annotations

import base64
import csv
import functools
import hashlib
import io
import re
import struct
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from .common import ASSETS, Problem, output, parse_xml, read_bytes

# These are snapshots linked on the provider sites, not claims of latest versions.
SOURCES = {
    "aws": (
        "https://aws.amazon.com/architecture/icons/",
        "https://d1.awsstatic.com/onedam/marketing-channels/website/public/shared/architecture-icon-release/Icon-package_07312026.5846e92413caa21490223536cc97f1269e44fa92.zip",
    ),
    "azure": (
        "https://learn.microsoft.com/en-us/azure/architecture/icons/",
        "https://arch-center.azureedge.net/icons/Azure_Public_Service_Icons_V25.zip",
    ),
    "gcp": (
        "https://cloud.google.com/icons",
        "https://services.google.com/fh/files/misc/core-products-icons.zip",
    ),
}
SNAPSHOT_HASHES = {
    "aws": "d2d166c453526471749d520e0db022c459abef759d2946cf2dd1d1c992dc6526",
    "azure": "f293d99252b3638557dd08ccbff9f2529083473d39b373fb2af29a7200351339",
    "gcp": "6531a10f58bc599c24d9a455d81dd757c1a03c3c43da9cddf639b859c1c1eece",
}
MAX_PACK = 128 * 1024 * 1024
MAX_ICON = 2 * 1024 * 1024
MAX_MEMBERS = 30000
ICON_STYLE = {
    "verticalLabelPosition": "bottom",
    "verticalAlign": "top",
    "align": "center",
    "spacingTop": 4,
    "aspect": "fixed",
    "outlineConnect": 0,
    "strokeColor": "none",
    "fillColor": "none",
    "fontSize": 14,
    "fontStyle": 0,
    "whiteSpace": "nowrap",
}


@functools.lru_cache(maxsize=1)
def icon_index():
    with (ASSETS / "icons.tsv").open(encoding="utf-8", newline="") as stream:
        return {row["id"]: row for row in csv.DictReader(stream, delimiter="\t")}


def icon_kind(row):
    if not row["id"].startswith("aws."):
        return "icon"
    return "resource" if row["ref"].startswith("shape:") else "service"


def icon_shape(key):
    row = icon_index().get(key)
    if not row:
        raise Problem(f"unknown icon {key!r}. Search icons or supply a native style or --asset.")
    provider, ref = key.split(".")[0], row["ref"]
    style = dict(ICON_STYLE)
    if row["fill"]:
        style["fillColor"] = row["fill"]
    kind = icon_kind(row)
    if kind == "resource":
        # AWS resources have their own stencil, without a solid service tile.
        style.update(shape="mxgraph.aws4." + ref.removeprefix("shape:"), gradientColor="none")
    elif provider == "aws":
        style.update(shape="mxgraph.aws4.resourceIcon", resIcon="mxgraph.aws4." + ref, strokeColor="#FFFFFF")
    elif provider == "k8s":
        style.update(shape="mxgraph.kubernetes.icon2", prIcon=ref, strokeColor="#FFFFFF")
    elif provider == "gcp":
        style.update(shape="mxgraph.gcp2." + ref, fillColor="#4285F4")
    elif provider == "azure":
        style.update(shape="image", image="img/lib/azure2/" + ref, imageAspect=1)
    elif provider == "net":
        style.update(shape="mxgraph.networks2." + ref, strokeColor="#214F74")
    ratio = float(row["aspect"])
    size = 40 if kind == "resource" else 48
    return {
        "id": key,
        "label": row["label"],
        "kind": kind,
        "style": style,
        "w": round(size * min(1, ratio)),
        "h": round(size / max(1, ratio)),
    }


def _check_url(provider, url):
    src, dst = urllib.parse.urlsplit(SOURCES[provider][1]), urllib.parse.urlsplit(url)
    if dst.scheme != "https" or dst.netloc != src.netloc or not dst.path.lower().endswith(".zip"):
        raise Problem(
            f"Expected an HTTPS ZIP from {src.netloc}. For another host, download manually and use --pack."
        )


class _Redirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, provider):
        self.provider = provider

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(self.provider, newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(provider, destination, *, url=None, sha256=None, force=False):
    """Fetch only when the user has requested it. Never extract a hierarchy."""
    page, default = SOURCES[provider]
    url = url or default
    if url == default and sha256 is None:
        sha256 = SNAPSHOT_HASHES[provider]
    _check_url(provider, url)
    if str(destination) == "-" or Path(destination).suffix.lower() != ".zip":
        raise Problem("Choose an output file with the .zip extension")
    if Path(destination).exists() and not force:
        raise Problem(f"{destination} exists. Use a new file name or --force.")
    opener = urllib.request.build_opener(_Redirect(provider))
    try:
        with opener.open(url, timeout=30) as response:
            _check_url(provider, response.geturl())
            data = response.read(MAX_PACK + 1)
    except OSError as exc:
        raise Problem(
            f"{exc}. Check {page} for a current download. Use 'icons search --pack' with a local ZIP."
        ) from exc
    if len(data) > MAX_PACK:
        raise Problem("Pack too large")
    digest = hashlib.sha256(data).hexdigest()
    if sha256 and digest != sha256.lower():
        raise Problem(f"SHA-256 mismatch. No file saved. Verify the package at {page}.")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        count = len(_members(archive))
    if not count:
        raise Problem(f"No supported images found. Check {page}")
    output(destination, data, force)
    return {
        "provider": provider,
        "page": page,
        "url": url,
        "sha256": digest,
        "file": str(destination),
        "members": count,
    }


def _image_name(name):
    p = PurePosixPath(name)
    return (
        "\\" not in name
        and not p.is_absolute()
        and ".." not in p.parts
        and "__MACOSX" not in p.parts
        and not p.name.startswith("._")
        and p.suffix.lower() in (".svg", ".png")
    )


def _members(archive):
    entries = archive.infolist()
    if len(entries) > MAX_MEMBERS:
        raise Problem("Too many ZIP entries")
    result = {}
    for entry in entries:
        name = entry.filename
        if (
            _image_name(name)
            and not entry.is_dir()
            and entry.file_size <= MAX_ICON
            and not entry.flag_bits & 1
        ):
            if name in result:
                raise Problem(f"ambiguous ZIP member {name!r}")
            result[name] = entry
    return result


def pack_entries(pack):
    root = Path(pack).resolve(strict=True)
    if not root.is_dir():
        if root.stat().st_size > MAX_PACK:
            raise Problem("Pack too large")
        with zipfile.ZipFile(root) as archive:
            return list(_members(archive))
    result = []
    for p in root.rglob("*"):
        name = p.relative_to(root).as_posix()
        if (
            _image_name(name)
            and p.is_file()
            and p.resolve().is_relative_to(root)
            and p.stat().st_size <= MAX_ICON
        ):
            result.append(name)
            if len(result) > MAX_MEMBERS:
                raise Problem("Too many files")
    return result


def extract(pack, member, destination, force=False):
    """Copy just the selected image to an explicit destination, never to member's path."""
    if not _image_name(member) or Path(destination).suffix.lower() != PurePosixPath(member).suffix.lower():
        raise Problem("Choose an exact .png or .svg member and the same extension for -o")
    root = Path(pack).resolve(strict=True)
    if root.is_dir():
        path = (root / member).resolve(strict=True)
        if not path.is_relative_to(root):
            raise Problem("Image must be inside the specified directory")
        data = read_bytes(path, MAX_ICON)
    else:
        if root.stat().st_size > MAX_PACK:
            raise Problem("Pack too large")
        with zipfile.ZipFile(root) as archive:
            entry = _members(archive).get(member)
            if not entry:
                raise Problem("Choose an exact member returned by 'icons search --pack'")
            with archive.open(entry) as stream:
                data = stream.read(MAX_ICON + 1)
    image_type(member, data)
    output(destination, data, force)
    return {"member": member, "file": str(destination), "sha256": hashlib.sha256(data).hexdigest()}


def _check_paint(text):
    if re.search(r"@import|javascript\s*:|expression\s*\(|\\|/\*|url\s*\(\s*(?!['\x22]?#)", text, re.I):
        raise Problem("SVG with external or dynamic CSS is unsupported. Use a static SVG or PNG.")


def image_type(name, data):
    """Accept small, static, self-contained assets. Not a sanitizer for unknown sites."""
    if len(data) > MAX_ICON:
        raise Problem("Image exceeds 2 MiB")
    ext = Path(name).suffix.lower()
    if ext == ".png":
        if not (
            data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            and data.endswith(b"IEND\xaeB\x60\x82")
            and len(data) >= 45
        ):
            raise Problem("Invalid PNG header or end")
        w, h = struct.unpack(">II", data[16:24])
        if not w or not h or w * h > 16777216:
            raise Problem("Unsupported image size")
        return "png"
    if ext != ".svg":
        raise Problem("Use .svg or .png")
    root = parse_xml(data)

    def local(key):
        return key.split("}")[-1].lower()

    if local(root.tag) != "svg":
        raise Problem("Expected an SVG root")
    for elem in root.iter():
        if not isinstance(elem.tag, str):
            continue
        tag = local(elem.tag)
        if tag in {
            "script",
            "foreignobject",
            "iframe",
            "object",
            "embed",
            "audio",
            "video",
            "image",
            "feimage",
            "set",
            "discard",
            "handler",
        } or tag.startswith("animate"):
            raise Problem(f"Unsupported SVG element {tag!r}. Choose a static icon or PNG.")
        if tag == "style":
            _check_paint("".join(elem.itertext()))
        for key, value in elem.attrib.items():
            key = local(key)
            if (
                key.startswith("on")
                or key in ("base", "src")
                or (key == "href" and not value.startswith("#"))
            ):
                raise Problem(f"Unsupported SVG attribute {key!r}")
            _check_paint(value)
    return "svg+xml"


def image_shape(path):
    data = read_bytes(path, MAX_ICON)
    kind = image_type(path, data)
    # The draw.io style parser treats ';' as a key separator. It infers base64 here.
    image = f"data:image/{kind}," + base64.b64encode(data).decode("ascii")
    return {"style": dict(ICON_STYLE, shape="image", image=image, imageAspect=1), "w": 48, "h": 48}
