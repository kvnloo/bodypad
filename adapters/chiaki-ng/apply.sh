#!/usr/bin/env bash
# Apply the bodypad input source to a chiaki-ng checkout.
# usage: apply.sh /path/to/chiaki-ng   (idempotent; refuses a tree it cannot patch)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tree="${1:?usage: apply.sh /path/to/chiaki-ng}"
cd "$tree"
test -f gui/src/streamsession.cpp || { echo "not a chiaki-ng tree: $tree" >&2; exit 2; }

cp "$here/bodypadinput.h" gui/include/bodypadinput.h
cp "$here/bodypadinput.cpp" "$here/bodypad_wire.h" gui/src/

python3 - <<'EOF'
import re, pathlib

def edit(path, fn):
    p = pathlib.Path(path); s = p.read_text(); t = fn(s)
    if t == s:
        return
    p.write_text(t)

def need(s, anchor):
    if anchor not in s:
        raise SystemExit(f"anchor not found, chiaki-ng changed: {anchor!r}")

def cmake(s):
    if "bodypadinput" in s:
        return s
    need(s, "find_package(Qt6 REQUIRED COMPONENTS Core Gui Concurrent Svg Qml Quick Widgets)")
    s = s.replace("COMPONENTS Core Gui Concurrent Svg Qml Quick Widgets)", "COMPONENTS Core Gui Concurrent Network Svg Qml Quick Widgets)", 1)
    need(s, "\tsrc/streamsession.cpp\n")
    s = s.replace("\tsrc/streamsession.cpp\n", "\tsrc/streamsession.cpp\n\tinclude/bodypadinput.h\n\tsrc/bodypadinput.cpp\n", 1)
    need(s, "Qt::Concurrent Qt::Svg")
    return s.replace("Qt::Concurrent Qt::Svg", "Qt::Concurrent Qt::Network Qt::Svg", 1)

def header(s):
    if "bodypadinput" in s:
        return s
    need(s, '#include "sessionlog.h"')
    s = s.replace('#include "sessionlog.h"', '#include "sessionlog.h"\n#include "bodypadinput.h"', 1)
    need(s, "\t\tChiakiControllerState keyboard_state;\n")
    return s.replace("\t\tChiakiControllerState keyboard_state;\n",
                     "\t\tChiakiControllerState keyboard_state;\n\t\tChiakiControllerState bodypad_state;\n\t\tBodypadInput *bodypad = nullptr;\n", 1)

def source(s):
    if "bodypad_state" in s:
        return s
    need(s, "\tchiaki_controller_state_set_idle(&keyboard_state);\n\tchiaki_controller_state_set_idle(&touch_state);\n")
    init = (
        "\tchiaki_controller_state_set_idle(&bodypad_state);\n"
        "\t// Camera body tracking (kvnloo/bodypad): BODYPAD_UDP_PORT=9944 enables it; BODYPAD_UDP_HOST defaults to 127.0.0.1.\n"
        "\tif(qEnvironmentVariableIsSet(\"BODYPAD_UDP_PORT\"))\n"
        "\t{\n"
        "\t\tbool port_ok = false;\n"
        "\t\tint port = qEnvironmentVariable(\"BODYPAD_UDP_PORT\").toInt(&port_ok);\n"
        "\t\tif(port_ok && port > 0 && port < 65536)\n"
        "\t\t{\n"
        "\t\t\tQHostAddress host(qEnvironmentVariable(\"BODYPAD_UDP_HOST\", \"127.0.0.1\"));\n"
        "\t\t\tbodypad = new BodypadInput(host, (quint16)port, &bodypad_state, this);\n"
        "\t\t\tconnect(bodypad, &BodypadInput::StateChanged, this, &StreamSession::SendFeedbackState);\n"
        "\t\t}\n"
        "\t}\n")
    s = s.replace("\tchiaki_controller_state_set_idle(&keyboard_state);\n\tchiaki_controller_state_set_idle(&touch_state);\n",
                  "\tchiaki_controller_state_set_idle(&keyboard_state);\n" + init + "\tchiaki_controller_state_set_idle(&touch_state);\n", 1)
    or_line = "\tchiaki_controller_state_or(&state, &state, &keyboard_state);\n"
    if s.count(or_line) != 2:
        raise SystemExit("expected exactly two feedback-state functions to patch")
    return s.replace(or_line, or_line + "\tchiaki_controller_state_or(&state, &state, &bodypad_state);\n")

edit("gui/CMakeLists.txt", cmake)
edit("gui/include/streamsession.h", header)
edit("gui/src/streamsession.cpp", source)
print("bodypad input source applied")
EOF
