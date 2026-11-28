#!/bin/sh
# Tale Stars installer for Open Minis.
# Signs TaleStars_v12.ipa with your own Apple Account's free team and installs it.
#
# In Minis › Settings › Terminal:
#
#   wget -qO- https://raw.githubusercontent.com/xyzAtanas/taleios/main/install/install.sh | sh
#
# Where raw.githubusercontent.com is blocked, use jsDelivr:
#
#   wget -qO- https://fastly.jsdelivr.net/gh/xyzAtanas/taleios@main/install/install.sh | sh
printf '%s\n' 'Tale Stars installer 1.0.0 · Open Minis · free Apple Account certificate'
set -eu
umask 077

version='1.0.0'
ipa_url='https://cdn.talemods.com/TaleStars_v12.ipa'
ipa_sha256='f0c579d303d1242ff86841663afbfc4496b770b915439918e793c9c363406598'
ipa_size='1383655602'
siboot_sha256='2d618601e6b54bd9c2d6ff24f31d2c14a79419e92eff4a33d9edcf31a77cfade'
siboot_size='12274664'
siboot_sources="https://raw.githubusercontent.com/FrizzleM/siboot/main/minis
https://fastly.jsdelivr.net/gh/FrizzleM/siboot@main/minis
https://gcore.jsdelivr.net/gh/FrizzleM/siboot@main/minis
https://cdn.jsdelivr.net/gh/FrizzleM/siboot@main/minis"
siboot_sources="${SIBOOT_BASE:-$siboot_sources}"

case "$(uname -s):$(uname -m)" in
    Linux:aarch64 | Linux:arm64) ;;
    *)
        printf '%s\n' 'Run this in the Shell Terminal inside Open Minis on an iPhone or iPad.' >&2
        exit 1
        ;;
esac
if ! command -v minis-open >/dev/null 2>&1; then
    printf '%s\n' 'Update Open Minis to version 1.16 or later and use its Shell Terminal.' >&2
    exit 1
fi
if ! command -v minis-bonjour >/dev/null 2>&1; then
    printf '%s\n' 'Open Minis 1.16 or later is required. Update it in the App Store.' >&2
    exit 1
fi
if ! command -v sha256sum >/dev/null 2>&1; then
    printf '%s\n' 'This Open Minis version does not provide the required SHA-256 verifier.' >&2
    exit 1
fi
if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
    printf '%s\n' 'This Open Minis version has no curl or wget. Update Open Minis.' >&2
    exit 1
fi

state="$HOME/.tale-stars-installer"
bin_dir="$state/bin"
downloads="$state/downloads"
mkdir -p "$bin_dir" "$downloads"
chmod 700 "$state" "$bin_dir" "$downloads"
siboot_bin="$bin_dir/siboot"
ipa_file="$downloads/TaleStars_v12.ipa"
siboot_part="$bin_dir/.download.$siboot_sha256.part"
ipa_part="$downloads/.download.$ipa_sha256.part"
progress_marker="$state/.progress.$$"
trap 'rm -f "$progress_marker"' 0
trap 'exit 130' INT
trap 'exit 143' TERM

matches_hash() {
    [ -f "$1" ] || return 1
    printf '%s  %s\n' "$2" "$1" | sha256sum -c - >/dev/null 2>&1
}

host() {
    printf '%s\n' "$1" | cut -d / -f 3
}

bytes() {
    counted=$(wc -c < "$1" 2>/dev/null) || counted=0
    set -- $counted
    counted=${1:-0}
    case "$counted" in
        '' | *[!0-9]*) counted=0 ;;
    esac
    printf '%s\n' "$counted"
}

# Resumable fetch. curl first, wget second; both write to the same partial file.
fetch() {
    if command -v curl >/dev/null 2>&1; then
        if curl --fail --location --connect-timeout 20 --speed-time 60 \
            --speed-limit 256 --continue-at - --silent --show-error \
            --output "$2" "$1"; then
            return 0
        fi
    fi
    if command -v wget >/dev/null 2>&1; then
        if command -v timeout >/dev/null 2>&1; then
            timeout 3600 wget -q -c -T 30 -O "$2" "$1"
        else
            wget -q -c -T 30 -O "$2" "$1"
        fi
        return $?
    fi
    return 1
}

# Newline updates Open Minis can display. Division by total/100 avoids
# overflowing the shell's arithmetic on the 1.3 GB IPA.
watch_download() {
    progress_file="$1"
    progress_total="$2"
    progress_label="$3"
    progress_last=-1
    progress_unit=$((progress_total / 100))
    [ "$progress_unit" -gt 0 ] || progress_unit=1
    while [ -f "$progress_marker" ] && kill -0 "$$" 2>/dev/null; do
        progress_bytes=$(bytes "$progress_file")
        progress_pct=$((progress_bytes / progress_unit))
        [ "$progress_pct" -gt 99 ] && progress_pct=99
        progress_step=$((progress_pct / 5 * 5))
        if [ "$progress_step" -gt "$progress_last" ]; then
            printf '%s %s%%\n' "$progress_label" "$progress_step"
            progress_last="$progress_step"
        fi
        sleep 1
    done
}

# One immutable file, checked against its SHA-256 before it is accepted.
download_verified() {
    label="$1"
    url="$2"
    part="$3"
    expected="$4"
    total="$5"
    if matches_hash "$part" "$expected"; then
        printf '%s already downloaded and verified\n' "$label"
        return 0
    fi
    attempt=1
    while [ "$attempt" -le 4 ]; do
        [ "$attempt" -gt 1 ] && printf 'Retrying %s...\n' "$label" >&2 || :
        completed=0
        : > "$progress_marker"
        watch_download "$part" "$total" "$label" &
        watcher_pid=$!
        if fetch "$url" "$part"; then
            completed=1
        fi
        rm -f "$progress_marker"
        kill "$watcher_pid" 2>/dev/null || :
        wait "$watcher_pid" 2>/dev/null || :
        if matches_hash "$part" "$expected"; then
            printf '%s verified\n' "$label"
            return 0
        fi
        if [ "$completed" -eq 1 ]; then
            printf '%s failed verification; starting clean.\n' "$label" >&2
            rm -f "$part"
        elif [ "$(bytes "$part")" -ge "$total" ]; then
            printf '%s is complete but wrong; starting clean.\n' "$label" >&2
            rm -f "$part"
        fi
        attempt=$((attempt + 1))
    done
    return 1
}

printf '%s\n' 'Needs: iOS 27+, Developer Mode on, LocalDevVPN connected, Wi-Fi, 1.4 GB free space.'
printf '%s\n' 'Keep Open Minis in front until setup finishes.'

if ! matches_hash "$siboot_bin" "$siboot_sha256"; then
    got=no
    for base in $siboot_sources; do
        printf 'Downloading siboot from %s...\n' "$(host "$base")"
        if download_verified 'siboot' "$base/bin/siboot-aarch64" \
            "$siboot_part" "$siboot_sha256" "$siboot_size"; then
            got=yes
            break
        fi
        printf 'siboot from %s failed; trying the next source.\n' "$(host "$base")" >&2
    done
    if [ "$got" != yes ] || ! matches_hash "$siboot_part" "$siboot_sha256"; then
        printf '%s\n' 'Could not download a verified siboot. Check the connection, then run the same command.' >&2
        exit 1
    fi
    chmod 700 "$siboot_part"
    mv -f "$siboot_part" "$siboot_bin"
fi
if ! matches_hash "$siboot_bin" "$siboot_sha256"; then
    printf '%s\n' 'The saved siboot failed verification.' >&2
    exit 1
fi
chmod 755 "$siboot_bin"
ln -sf "$siboot_bin" /usr/local/bin/siboot 2>/dev/null || :

if ! matches_hash "$ipa_file" "$ipa_sha256"; then
    rm -f "$ipa_file"
    printf 'Downloading Tale Stars IPA (%s bytes)...\n' "$ipa_size"
    if ! download_verified 'Tale Stars IPA' "$ipa_url" "$ipa_part" \
        "$ipa_sha256" "$ipa_size"; then
        printf '%s\n' 'The IPA download did not verify. Check the connection, then run the same command; a good partial file is reused.' >&2
        exit 1
    fi
    chmod 600 "$ipa_part"
    mv -f "$ipa_part" "$ipa_file"
fi
if ! matches_hash "$ipa_file" "$ipa_sha256"; then
    printf '%s\n' 'The saved Tale Stars IPA failed verification.' >&2
    exit 1
fi
chmod 600 "$ipa_file"

printf '%s\n' 'IPA verified. Opening siboot.'
printf '%s\n' 'Choose the Free team when it asks which developer team signs.'
printf '%s\n' 'After install: Settings › General › VPN & Device Management › your Apple Account › Trust.'
set -- --ipa "$ipa_file" "$@"

# Piped into sh, stdin is this script; siboot's prompts need the terminal.
if [ -t 0 ]; then
    exec "$siboot_bin" "$@"
elif [ -r /dev/tty ] && (: < /dev/tty) 2>/dev/null; then
    exec "$siboot_bin" "$@" < /dev/tty
else
    exec "$siboot_bin" "$@"
fi
