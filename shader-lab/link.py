"""Incrementally link a separate lab DSO from cached Chromium 158 Ninja edges."""

from pathlib import Path
import subprocess, re, os

if not __debug__:
    raise RuntimeError("Run with Python assertions enabled")
mode = os.environ.get("CEF_LAB_MODE", "angle")
if mode == "preserved-msaa":
    from preserved_msaa import transform

    directory = "ff_export_lab"
    target = "obj/third_party/blink/renderer/platform"
    cc = Path(target + "/platform.ninja").read_text()
    archive = target + "/libblink_platform.a"
    obj = target + "/platform/drawing_buffer.o"
    filename = "drawing_buffer.cc"
    source = transform(
        Path(
            "../../third_party/blink/renderer/platform/graphics/gpu/drawing_buffer.cc"
        ).read_text()
    )
elif mode in ("angle", "canvas"):
    directory = "ff_shader_lab"
    cc = Path("obj/third_party/angle/translator.ninja").read_text()
    obj = "obj/third_party/angle/translator/Compiler.o"
    archive = "obj/third_party/angle/libtranslator.a"
    filename = "Compiler.cpp"
    angle = Path(
        "../../third_party/angle/src/compiler/translator/Compiler.cpp"
    ).read_text()
    anchor = "    const bool hasAnyClipCullDistance ="
    assert angle.count(anchor) == 2
    include = "auto.inc" if mode == "canvas" else "pass.inc"
    source = angle.replace(
        anchor, (Path("/lab") / include).read_text() + "\n" + anchor, 1
    )
    if mode == "canvas":
        directory = "ff_canvas_lab"
else:
    raise ValueError("Unknown CEF_LAB_MODE")

lab = Path(directory)
lab.mkdir(exist_ok=True)
rules = Path("toolchain.ninja").read_text()


def rule(name):
    return re.search("^rule " + name + r"\n(?:  .*\n)+", rules, re.M)[0]


link = (
    Path("obj/cef/libcef.ninja")
    .read_text()
    .split("build ./libcef.so ./libcef.so.TOC: solink ")[1]
    .split("\nbuild ")[0]
)
inputs, *settings = link.splitlines()
inputs = inputs.split(" |")[0]
ninja = f"builddir = {directory}\npool build_toolchain_link_pool\n  depth = 1\n"
ninja += rule("cxx").replace(
    "${target_out_dir}/${label_name}/${source_name_part}.o", "${out}"
) + rule("solink")


def compile_unit(cc, archive, obj, filename, source):
    global inputs, ninja
    assert inputs.split().count(archive) == 1
    members = (
        cc.split("build " + archive + ": alink ")[1].splitlines()[0].split(" |")[0]
    )
    assert members.split().count(obj) == 1
    local = directory + "/" + Path(obj).name
    inputs = inputs.replace(archive, members.replace(obj, local))
    (lab / filename).write_text(source)
    edge = lab / (filename + ".ninja")
    edge.write_text(
        cc.split("build ")[0]
        + f"\nbuild {local}: cxx {directory}/{filename}\n  source_name_part = {Path(obj).stem}\n"
    )
    ninja += f"subninja {edge}\n"


compile_unit(cc, archive, obj, filename, source)
if mode == "canvas":
    import canvas_lab

    for folder, target, lib, path, transform in [
        (
            "platform",
            "platform",
            "libblink_platform",
            "graphics/gpu/drawing_buffer.cc",
            canvas_lab.drawing,
        ),
        (
            "modules/webgl",
            "webgl",
            "libwebgl",
            "webgl_rendering_context_base.cc",
            canvas_lab.webgl,
        ),
    ]:
        base = f"third_party/blink/renderer/{folder}"
        src = Path("../..") / base / path
        dest = Path("obj") / base
        compile_unit(
            (dest / (target + ".ninja")).read_text(),
            str(dest / (lib + ".a")),
            str(dest / target / (src.stem + ".o")),
            src.name,
            transform(src.read_text()),
        )

ninja += (
    f"target_output_name = libcef\nbuild {directory}/libcef.so {directory}/libcef.so.TOC: solink "
    + inputs
    + "\n"
)
ninja += (
    "\n".join(
        f"  output_dir = {directory}" if s.startswith("  output_dir =") else s
        for s in settings
    )
    + "\n"
)
(lab / "build.ninja").write_text(ninja)
subprocess.run(
    [
        "../../third_party/ninja/ninja",
        "-j2",
        "-f",
        str(lab / "build.ninja"),
        str(lab / "libcef.so"),
    ],
    check=True,
)
