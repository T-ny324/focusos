# Using FocusOS on an iPad or iPhone

FocusOS stays a single server on your Mac with one SQLite database. The iPad and the phone are just
browsers that open it over [Tailscale](https://tailscale.com), a private network between your own
devices. Nothing is synced or copied, so every device sees the same data immediately.

```
iPhone / iPad ──(Tailscale, HTTPS)──► Mac: tailscale serve ──► 127.0.0.1:8321 FocusOS ──► data/focusos.db
```

The server keeps listening on `127.0.0.1` only. Devices on your Wi-Fi can't reach it, and neither
can the internet. Only devices on your tailnet can, and FocusOS has no login, so **every device and
every person on your tailnet gets full access**. Keep the tailnet to your own devices, and don't
share this Mac with other Tailscale users. **Never run `tailscale funnel` for FocusOS**: funnel
publishes to the whole internet. The setup script refuses to run while funnel is on for this Mac.

## One-time setup

1. **Keep the server running.** Run `make build && scripts/install-launchd.sh`, so it starts at login
   and restarts by itself. After `git pull`, run `make build` and the script again.
2. **Install Tailscale** on the Mac ([download](https://tailscale.com/download/mac)), the iPad and
   the iPhone (App Store), and sign in with the same account on all three.
3. **Enable HTTPS for the tailnet.** Open the Tailscale admin console → DNS, and turn on MagicDNS and
   HTTPS Certificates. If you skip this, the next step prints a link to the setting.
4. **Run `scripts/setup-tailscale.sh`** on the Mac. It prints an address like
   `https://your-mac.tail1234.ts.net`. The setting survives reboots. `--off` undoes it.
5. **On each device**, open that address in Safari, then Share → **Add to Home Screen**. FocusOS
   then opens full screen with its own icon, like an app.

## Keep the Mac reachable

Your devices can only reach FocusOS while the Mac is awake and online. When the Mac is plugged in,
turn on System Settings → Battery → Options → **"Prevent automatic sleeping on power adapter when the
display is off"** (on a desktop Mac: System Settings → Energy). While the Mac sleeps, the app can't load. If
it was already open, it shows "server offline" in the top bar and catches up when the Mac wakes.

## Using it by touch

- **Navigation.** On a phone, the ☰ button at the top left opens the page list. An iPad in either
  orientation keeps the sidebar.
- **Quick actions.** The round **+** button (bottom right, touch screens only) does what the global
  keys do on the Mac. It can log a question, start or skip the next block, and log a distraction
  while a session is running.
- **Keyboard hints** are hidden on touch screens. iPadOS counts as a touch screen even with a Magic
  Keyboard attached, so the hints stay hidden there too, but every shortcut still works. Press `?`
  for the list.

## Notes

- **Day boundaries** come from the server (04:00 Europe/London), not from the device's clock.
- **The Claude tutor** (Claude Desktop with the MCP server) still runs on the Mac. Day plans it
  writes appear on the phone straight away.
- **Development.** `make dev` serves Vite on `127.0.0.1:5173`, which is not shared through
  Tailscale. To test on a device, run `make build` and use the served app.
- **Claude Code / Claude Desktop drop connections (ECONNRESET) while Tailscale is on.** On this Mac,
  Tailscale's DNS setting broke IPv6 connections to Anthropic (TLS handshake failures, IPv4 fine).
  Fix: `tailscale set --accept-dns=false` on the Mac (Tailscale → Settings → untick "Use Tailscale
  DNS settings"). The phone keeps its own Tailscale DNS, so the `….ts.net` address still works there.
  On the Mac itself, open `http://127.0.0.1:8321`. Check: `curl -6 -s -o /dev/null -w '%{http_code}'
  https://api.anthropic.com/` should print 404, not 000.
- **Troubleshooting.** Run `tailscale serve status` on the Mac. On the device, check that Tailscale
  says Connected. `curl http://127.0.0.1:8321/api/health` on the Mac tells you whether FocusOS
  itself is up.
