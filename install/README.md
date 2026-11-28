# Tale Stars installer for Open Minis

`install.sh` downloads a pinned `siboot` binary, downloads and SHA-256-verifies
`TaleStars_v12.ipa`, then signs and installs it with your own Apple Account's
free team. No computer, paid certificate, or third-party signing service.

## Requirements

- iOS 27 or later
- Open Minis 1.16 or later
- LocalDevVPN connected
- Developer Mode on
- Wi-Fi
- About 1.4 GB of free space

## Run

In Open Minis: **Minis › Settings › Terminal**, then paste:

```sh
wget -qO- https://raw.githubusercontent.com/xyzAtanas/taleios/main/install/install.sh | sh
```

If `raw.githubusercontent.com` is blocked:

```sh
wget -qO- https://fastly.jsdelivr.net/gh/xyzAtanas/taleios@main/install/install.sh | sh
```

The same command can be opened directly in Open Minis:

```text
minis://open_terminal?init_command=wget%20-qO-%20https%3A%2F%2Fraw.githubusercontent.com%2FxyzAtanas%2Ftaleios%2Fmain%2Finstall%2Finstall.sh%20%7C%20sh
```

When siboot asks which developer team signs, choose the **Free** team. Keep
Open Minis in front until it reports that the app is installed. Then trust the
certificate under **Settings › General › VPN & Device Management › your Apple
Account › Trust**.

Free-team certificates last seven days. Run the same command again before or
after expiry to renew; the verified IPA and pairing are reused.

## What it downloads

- `siboot` from `FrizzleM/siboot`, pinned to SHA-256
  `2d618601e6b54bd9c2d6ff24f31d2c14a79419e92eff4a33d9edcf31a77cfade`
- `TaleStars_v12.ipa` from `https://cdn.talemods.com/TaleStars_v12.ipa`, pinned
  to SHA-256 `f0c579d303d1242ff86841663afbfc4496b770b915439918e793c9c363406598`

Downloads are kept in `~/.tale-stars-installer`. A partial download is reused on
the next run, and a file that fails verification is never executed or installed.
