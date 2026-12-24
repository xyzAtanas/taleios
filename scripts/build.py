#!/usr/bin/env python3
"""Tidy certificates, sign the IPA and build install plists.

Steps:
  1. --source DIR: unpack every *.zip, find the .p12 + .mobileprovision pair,
     skip expired certificates (certificate or provisioning profile expired),
     and write certs/<slug>/{cert.pem,key.pem,profile.mobileprovision}.
     Revocation status is NOT checked.
  2. --ipa FILE --zsign BIN: sign the IPA once per certificate into ipas/<slug>.ipa.
  3. Always: rebuild plists/<slug>.plist and plists/index.json.

Passwords tried for each .p12: 1, khoindvn.io.vn, khoindvn.
"""
import argparse
import datetime
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from urllib.parse import quote

PASSWORDS = ["1", "khoindvn.io.vn", "khoindvn"]
DEFAULT_BASE_URL = "https://xyzatanas.github.io/taleios/"
DEFAULT_RELEASE_URL = "https://github.com/xyzAtanas/taleios/releases/download/v12.1"
BUNDLE_ID = "com.supercell.laser"
BUNDLE_VERSION = "70.877"
APP_TITLE = "Brawl Stars"


def slugify(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return re.sub(r"-+", "-", s)


def read_profile(data):
    m = re.search(rb"<\?xml.*?</plist>", data, re.S)
    if not m:
        raise ValueError("provisioning profile has no plist")
    pl = plistlib.loads(m.group(0))
    exp = pl.get("ExpirationDate")
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=datetime.timezone.utc)
    pl["ExpirationDate"] = exp
    return pl


def cert_expiry(cert_pem):
    out = subprocess.run(
        ["openssl", "x509", "-noout", "-enddate"],
        input=cert_pem,
        capture_output=True,
        check=True,
    ).stdout.decode()
    value = out.strip().split("=", 1)[1]
    return datetime.datetime.strptime(value, "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=datetime.timezone.utc
    )


def p12_extract(p12_path, password, flag):
    base = ["openssl", "pkcs12", "-in", p12_path, "-passin", "pass:" + password]
    proc = subprocess.run(base + flag + ["-legacy"], capture_output=True)
    if not proc.stdout or b"BEGIN" not in proc.stdout:
        proc = subprocess.run(base + flag, capture_output=True)
    return proc.stdout


def find_pair(root):
    p12 = None
    profiles = []
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if f.startswith("._"):
                continue
            path = os.path.join(dirpath, f)
            if f.lower().endswith(".p12"):
                p12 = path
            elif f.lower().endswith(".mobileprovision"):
                profiles.append(path)
    return p12, profiles


def tidy_from_source(source, certs_dir, now):
    os.makedirs(certs_dir, exist_ok=True)
    result = []
    for entry in sorted(os.listdir(source)):
        if not entry.lower().endswith(".zip"):
            continue
        zip_path = os.path.join(source, entry)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    zf.extractall(tmp)
            except zipfile.BadZipFile:
                print("skip bad zip:", entry)
                continue
            p12, profiles = find_pair(tmp)
            if not p12 or not profiles:
                print("skip (no p12/profile):", entry)
                continue
            password = None
            cert_pem = key_pem = None
            for pw in PASSWORDS:
                cert_pem = p12_extract(p12, pw, ["-clcerts", "-nokeys"])
                if b"BEGIN CERTIFICATE" in cert_pem:
                    key_pem = p12_extract(p12, pw, ["-nocerts", "-nodes"])
                    if b"BEGIN" in key_pem:
                        password = pw
                        break
            if not password:
                print("skip (password not found):", entry)
                continue

            # Pick the profile with the latest expiry date.
            best = None
            for prof_path in profiles:
                data = open(prof_path, "rb").read()
                try:
                    pl = read_profile(data)
                except Exception:
                    continue
                exp = pl["ExpirationDate"]
                if best is None or exp > best[0]:
                    best = (exp, prof_path, data, pl)
            if not best:
                print("skip (bad profile):", entry)
                continue
            prof_exp, _prof_path, prof_data, prof_pl = best
            c_exp = cert_expiry(cert_pem)

            # Exclude expired certificates/profiles. Do NOT check revocation.
            if c_exp <= now:
                print("skip expired cert:", entry, "expired", c_exp)
                continue
            if prof_exp <= now:
                print("skip expired profile:", entry, "expired", prof_exp)
                continue

            slug = slugify(os.path.splitext(entry)[0])
            out = os.path.join(certs_dir, slug)
            os.makedirs(out, exist_ok=True)
            open(os.path.join(out, "cert.pem"), "wb").write(cert_pem)
            open(os.path.join(out, "key.pem"), "wb").write(key_pem)
            open(os.path.join(out, "profile.mobileprovision"), "wb").write(prof_data)
            result.append(slug)
            print(
                "kept:",
                slug,
                "| cert expires",
                c_exp.date(),
                "| profile expires",
                prof_exp.date(),
            )
    return result


def bundle_id_for(pl):
    appid = pl.get("Entitlements", {}).get("application-identifier", "")
    if "." in appid:
        suffix = appid.split(".", 1)[1]
        if suffix and "*" not in suffix:
            return suffix
    return BUNDLE_ID


def sign_all(certs_dir, ipa, zsign, ipas_dir, work_dir):
    os.makedirs(ipas_dir, exist_ok=True)
    for slug in sorted(os.listdir(certs_dir)):
        cdir = os.path.join(certs_dir, slug)
        if not os.path.isfile(os.path.join(cdir, "key.pem")):
            continue
        prof_path = os.path.join(cdir, "profile.mobileprovision")
        pl = read_profile(open(prof_path, "rb").read())
        out = os.path.join(ipas_dir, slug + ".ipa")
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            print("exists:", out, flush=True)
            continue
        cmd = [
            zsign,
            "-q",
            "-z",
            "1",
            "-b",
            bundle_id_for(pl),
            "-k",
            os.path.join(cdir, "key.pem"),
            "-c",
            os.path.join(cdir, "cert.pem"),
            "-m",
            prof_path,
            "-o",
            out,
            "-t",
            work_dir,
            ipa,
        ]
        print("signing:", slug, flush=True)
        subprocess.run(cmd, check=True)
        print("signed:", out, os.path.getsize(out), "bytes", flush=True)


def build_plists(certs_dir, plists_dir, base_url, release_url):
    os.makedirs(plists_dir, exist_ok=True)
    entries = []
    for slug in sorted(os.listdir(certs_dir)):
        cdir = os.path.join(certs_dir, slug)
        prof_path = os.path.join(cdir, "profile.mobileprovision")
        if not os.path.isfile(prof_path):
            continue
        pl = read_profile(open(prof_path, "rb").read())
        team = pl.get("TeamName") or ", ".join(pl.get("TeamIdentifier", []))
        manifest = {
            "items": [
                {
                    "assets": [
                        {
                            "kind": "software-package",
                            "url": release_url.rstrip("/") + "/" + quote(slug) + ".ipa",
                        }
                    ],
                    "metadata": {
                        "bundle-identifier": bundle_id_for(pl),
                        "bundle-version": BUNDLE_VERSION,
                        "kind": "software",
                        "title": APP_TITLE,
                        "subtitle": team,
                    },
                }
            ]
        }
        plist_path = os.path.join(plists_dir, slug + ".plist")
        with open(plist_path, "wb") as fh:
            plistlib.dump(manifest, fh, fmt=plistlib.FMT_XML)
        entries.append(
            {
                "slug": slug,
                "plist": "plists/" + slug + ".plist",
                "team": team,
                "profile": pl.get("Name"),
                "bundle_id": bundle_id_for(pl),
                "expires": pl["ExpirationDate"].strftime("%Y-%m-%d"),
                "ipa": release_url.rstrip("/") + "/" + quote(slug) + ".ipa",
            }
        )
    index = {
        "app": APP_TITLE,
        "version": BUNDLE_VERSION,
        "base_url": base_url,
        "entries": entries,
    }
    with open(os.path.join(plists_dir, "index.json"), "w") as fh:
        json.dump(index, fh, indent=2)
        fh.write("\n")
    print("plists:", len(entries))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--source", help="folder with certificate .zip files")
    ap.add_argument("--ipa", help="unsigned .ipa file")
    ap.add_argument("--zsign", help="path to zsign binary")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--release-url", default=DEFAULT_RELEASE_URL)
    ap.add_argument("--now", help="ISO time to use as current time")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    certs_dir = os.path.join(root, "certs")
    plists_dir = os.path.join(root, "plists")
    ipas_dir = os.path.join(root, "ipas")
    now = (
        datetime.datetime.fromisoformat(args.now).replace(tzinfo=datetime.timezone.utc)
        if args.now
        else datetime.datetime.now(datetime.timezone.utc)
    )
    if args.source:
        tidy_from_source(os.path.abspath(args.source), certs_dir, now)
    if args.ipa and args.zsign:
        work = os.path.join(root, ".zsign-work")
        os.makedirs(work, exist_ok=True)
        try:
            sign_all(certs_dir, os.path.abspath(args.ipa), os.path.abspath(args.zsign), ipas_dir, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    build_plists(certs_dir, plists_dir, args.base_url, args.release_url)


if __name__ == "__main__":
    main()
