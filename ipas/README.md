# Signed IPAs

The signed `TaleStars_v12.1.ipa` builds are published as release assets for tag `v12.1`:

`https://github.com/xyzAtanas/taleios/releases/download/v12.1/<slug>.ipa`

The plist files in `../plists` point to those URLs.
A signed IPA is about 2 GB, so GitHub blocks it from the repository itself (100 MB file limit).
The GitHub Actions workflow `.github/workflows/sign.yml` signs the IPA with every certificate in
`../certs` and uploads the results to the release.
