# DeepGlottt apps

Native clients that sit next to the web app. They never copy core code: they open the same `web/`
interface served by the DeepGlottt server, or talk to its API.

| Folder | What it builds | Platform |
|---|---|---|
| `mac/` | **DeepGlottt.app**: the web UI in its own window; while it is open it runs the local model and the Claude bridge for the server | macOS (Apple Silicon) |
| `mac/` | **Glotti.app**: a small desktop companion that follows your streak and opens DeepGlottt when clicked | macOS |

Build both with (addresses go in `local.env`, which stays out of git):

```bash
cp apps/mac/local.env.example apps/mac/local.env   # then fill it in
apps/mac/build.sh   # installs ~/Applications/DeepGlottt.app and ~/Applications/Glotti.app
```

Nothing is registered to run at login: the model and the bridge run only while DeepGlottt.app is
open, and Glotti's "Open at login" toggle is off by default.
