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
elif mode == "angle":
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
    source = angle.replace(anchor, Path("/lab/pass.inc").read_text() + "\n" + anchor, 1)
else:
    raise ValueError("Unknown CEF_LAB_MODE")

lab = Path(directory)
lab.mkdir(exist_ok=True)
(lab / filename).write_text(source)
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
assert inputs.split().count(archive) == 1
members = cc.split("build " + archive + ": alink ")[1].splitlines()[0].split(" |")[0]
assert members.split().count(obj) == 1
local = directory + "/" + Path(obj).name
ninja = f"builddir = {directory}\npool build_toolchain_link_pool\n  depth = 1\n"
ninja += rule("cxx").replace(
    "${target_out_dir}/${label_name}/${source_name_part}.o", "${out}"
) + rule("solink")
ninja += cc.split("build ")[0] + "\n"
ninja += f"build {local}: cxx {directory}/{filename}\n  source_name_part = {Path(obj).stem}\n"
ninja += (
    f"target_output_name = libcef\nbuild {directory}/libcef.so {directory}/libcef.so.TOC: solink "
    + inputs.replace(archive, members.replace(obj, local))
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
