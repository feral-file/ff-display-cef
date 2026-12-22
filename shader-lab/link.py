"""Incrementally link a separate lab DSO from cached Chromium 158 Ninja edges."""

from pathlib import Path
import subprocess, re

out = Path.cwd()
lab = out / "ff_shader_lab"
lab.mkdir(exist_ok=True)
angle = Path("../../third_party/angle/src/compiler/translator/Compiler.cpp").read_text()
anchor = "    const bool hasAnyClipCullDistance ="
assert angle.count(anchor) == 2
(lab / "Compiler.cpp").write_text(
    angle.replace(anchor, Path("/lab/pass.inc").read_text() + "\n" + anchor, 1)
)
rules = Path("toolchain.ninja").read_text()


def rule(name):
    return re.search("^rule " + name + r"\n(?:  .*\n)+", rules, re.M)[0]


cc = Path("obj/third_party/angle/translator.ninja").read_text()
obj = "obj/third_party/angle/translator/Compiler.o"
link = (
    Path("obj/cef/libcef.ninja")
    .read_text()
    .split("build ./libcef.so ./libcef.so.TOC: solink ")[1]
    .split("\nbuild ")[0]
)
inputs, *settings = link.splitlines()
inputs = inputs.split(" |")[0]
archive = "obj/third_party/angle/libtranslator.a"
assert inputs.split().count(archive) == 1
members = cc.split("build " + archive + ": alink ")[1].splitlines()[0].split(" |")[0]
assert members.split().count(obj) == 1
local = "ff_shader_lab/Compiler.o"
ninja = "builddir = ff_shader_lab\npool build_toolchain_link_pool\n  depth = 1\n"
ninja += rule("cxx").replace(
    "${target_out_dir}/${label_name}/${source_name_part}.o", "${out}"
) + rule("solink")
ninja += cc.split("build ")[0] + "\n"
ninja += (
    "build " + local + ": cxx ff_shader_lab/Compiler.cpp\n  source_name_part = Compiler\n"
)
ninja += (
    "target_output_name = libcef\nbuild ff_shader_lab/libcef.so ff_shader_lab/libcef.so.TOC: solink "
    + inputs.replace(archive, members.replace(obj, local))
    + "\n"
)
ninja += (
    "\n".join(
        "  output_dir = ff_shader_lab" if s.startswith("  output_dir =") else s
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
        "ff_shader_lab/build.ninja",
        "ff_shader_lab/libcef.so",
    ],
    check=True,
)
