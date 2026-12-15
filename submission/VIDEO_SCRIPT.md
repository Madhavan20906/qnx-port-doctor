# Video script: qnx-port-doctor (target 2:30, hard limit 3:00)

**Setup:** a terminal where `qnxsdp-env.bat` has been run; RTKLIB and mosquitto cloned; VS Code with the SARIF Viewer extension open on RTKLIB. Font size up (Ctrl +).

| Time | Screen | Say |
|---|---|---|
| 0:00–0:15 | README header | "Porting a Linux C library to QNX starts with the same half-day of grep and guesswork. qnx-port-doctor turns that into one command, with answers checked against your real QNX SDP." |
| 0:15–0:45 | `qnx-port-doctor scan mosquitto` | Scroll the output. "40-plus rules: epoll, Linux headers, librt, missing libsocket. Note it understands context: epoll here is behind WITH_EPOLL, so it says turn that option off, not rewrite it." |
| 0:45–1:10 | `qnx-port-doctor scan RTKLIB --sdp %QNX_TARGET% --generate` | "With --sdp, every uncertain finding is checked against the actual QNX 8.0 headers on disk." Point at "re-graded against real headers". "And --generate writes a QNX CMake toolchain and build scripts." Show the `qnx/` folder. |
| 1:10–1:30 | `--open` HTML report: click a file in "Where the port work is", expand a rule, show the code context; then 5 s of VS Code's Problems panel via SARIF | "Every finding, in context, with the QNX fix. Click a file to see only its work. The same findings land in VS Code's Problems panel, and in CI, --fail-on error gates pull requests." |
| 1:30–2:00 | rtklib-qnx README + VM running `run_tests_qnx.sh` (one shot) | "It's not a toy: I used it to port RTKLIB, centimeter-level GNSS positioning, to QNX 8.0. That's my other entry. It also found a real bug in paho.mqtt.c, which claims QNX support. I've written a fix for it." |
| 2:00–2:20 | README validation table | "Validated on mosquitto, libzmq, paho and RTKLIB; every scan under 2 seconds." |
| 2:20–2:30 | Repo page | "Pure Python, no dependencies, MIT licensed. pip install and point it at your project." |

Mention the codelab in the description, not the video.
