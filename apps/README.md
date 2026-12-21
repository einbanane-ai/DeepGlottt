# DeepGlottt apps

Native apps around the web interface. DeepGlottt for Mac bundles the code and the built `web/`
interface and runs them on the Mac itself; the companion apps open the interface of a DeepGlottt
server, or talk to its API. None of them has its own copy of the learning features.

| Folder | What it builds | Platform |
|---|---|---|
| `desktop/` | **DeepGlottt for Mac and Linux**: the whole app on one computer. Its setup asks which AI and which extras, then downloads only those; it runs the server and the web interface while it's open | macOS 12+ (Apple Silicon or Intel); Linux (.deb, Ubuntu 22.04+ / Debian 12) |
| `mac/` | **DeepGlottt.app**: the web UI in its own window; while it is open it runs the local model and the Claude bridge for the server | macOS (Apple Silicon) |
| `mac/` | **Glotti.app**: a small desktop companion that follows your streak and opens DeepGlottt when clicked | macOS |

Build DeepGlottt for Mac with `apps/desktop/build.sh` (needs Node, Rust and `cargo install tauri-cli`;
the disk image lands in `apps/desktop/src-tauri/target/universal-apple-darwin/release/bundle/dmg/`).
For Linux, stage the payload with `apps/desktop/build.sh --stage`, then run
`apps/desktop/linux/build.sh` on a Linux machine with Docker (the `.deb` lands in
`apps/desktop/linux/dist/`).

The server companion apps are built with (addresses go in `local.env`, which stays out of git):

```bash
cp apps/mac/local.env.example apps/mac/local.env   # then fill it in
apps/mac/build.sh   # installs ~/Applications/DeepGlottt.app and ~/Applications/Glotti.app
```

Nothing is registered to run at login: the model and the bridge run only while DeepGlottt.app is
open, and Glotti's "Open at login" toggle is off by default.
