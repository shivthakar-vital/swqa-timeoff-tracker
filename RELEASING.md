# Cutting a release

Every installed copy of Expedition updates itself from this repo's GitHub
Releases, so a release is how a change reaches the team.

## Versioning

One number, `vMAJOR.MINOR.PATCH`, in two places that must agree:

| Where | |
|---|---|
| the git tag | `v1.0.0`, which is what the release carries |
| `src/app_info.py` | `APP_VERSION`, stamped into the app and compared by the updater |

| Bump | When |
|---|---|
| patch | a fix, no change to how anything is used |
| minor | a new page, view, report or setting |
| major | something people have to re-learn or re-do by hand (a new setup step, a sheet layout change) |

## Steps

1. Set `APP_VERSION` in `src/app_info.py`.
2. Add a `## vX.Y.Z` section to the top of `CHANGELOG.md`. It **is** the
   release body. Write it for teammates: what they'll notice, not the code.
3. Check, commit, tag, push:

   ```bash
   python3 tests/test_sheet.py && python3 tests/test_writes.py
   python3 scripts/release_notes.py --check v1.1.0
   git commit -am "v1.1.0: short summary"
   git push
   git tag -a v1.1.0 -m "v1.1.0"
   git push origin v1.1.0
   ```

Pushing the tag runs `.github/workflows/release.yml`: it runs the tests, fails
fast if the tag and `APP_VERSION` disagree or the changelog has no entry,
builds the app on a macOS runner, and publishes the release with
`Expedition-mac.zip` attached.

**That zip is what every installed copy downloads.** A release without it
leaves everyone where they are. If the workflow fails, fix it and re-tag rather
than publishing by hand.

Before tagging, it's worth a local build:

```bash
./scripts/build_mac.sh --install   # it builds, and it runs
```

## Taking one back

```bash
gh release delete v1.1.0 --yes
git push origin :refs/tags/v1.1.0
git tag -d v1.1.0
```

Anyone who already updated keeps that version, so publish a fixed release with
a higher number rather than re-using one.
