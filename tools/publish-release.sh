#!/usr/bin/env bash
# Publishes a tested build of main, but only when it has a new product version.
# Run by .github/workflows/native.yml; the rules are in docs/versioning.md.
#
#   tools/publish-release.sh plan                 # publish=true|false
#   tools/publish-release.sh publish <packages>
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
version=$(python3 tools/release.py version)
# Installed clients and servers only accept releases with this tag, and find
# the commit in it. Another tag would cut every one of them off from updates.
tag="client-$GITHUB_SHA"

# The tag people use, such as v0.99.1. Never moves once it is there.
name_version() { # <version> <commit>
    if ! gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/v$1" >/dev/null 2>&1; then
        gh api "repos/$GITHUB_REPOSITORY/git/refs" -f ref="refs/tags/v$1" -f sha="$2" >/dev/null
        echo "Tagged $2 as v$1."
    fi
}

plan() {
    local latest released action status
    latest=$(gh release view --repo "$GITHUB_REPOSITORY" --json tagName --jq .tagName)
    if [[ ! $latest =~ ^client-[0-9a-f]{40}$ ]]; then
        echo "::error::The latest release is $latest. Installed copies cannot update from it; mark a client-<commit> release as latest."
        exit 1
    fi
    released=$(gh api -H 'Accept: application/vnd.github.raw' \
        "repos/$GITHUB_REPOSITORY/contents/native/Cargo.toml?ref=${latest#client-}" |
        sed -n 's/^version *= *"\(.*\)"/\1/p' | head -n 1)
    action=$(python3 tools/release.py decide "$released")
    if [[ $action == skip ]]; then
        # Also mends a release whose version tag failed.
        name_version "$released" "${latest#client-}"
        echo "::notice::SARE $released is released already, so this build stays a build. Raise the version to release it."
        echo "publish=false" >> "$GITHUB_OUTPUT"
        return
    fi
    # Runs on main take turns, so main may have moved on while this one was
    # building. Publish it all the same, but never on top of a newer release.
    status=$(gh api "repos/$GITHUB_REPOSITORY/compare/${latest#client-}...$GITHUB_SHA" --jq .status)
    if [[ $status != ahead ]]; then
        echo "::error::$GITHUB_SHA is not newer than the published $latest."
        exit 1
    fi
    if gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/v$version" >/dev/null 2>&1; then
        echo "::error::v$version is taken by another commit. A version is released once; use the next one."
        exit 1
    fi
    echo "publish=true" >> "$GITHUB_OUTPUT"
}

publish() {
    local packages=$1 name existing
    local files=()
    for name in SARE-Setup.exe SARE-windows-test.zip SARE-linux-test.zip SARE-server-windows.zip \
        SARE-server-linux.zip SARE-Interiors-Blender.zip; do
        test -f "$packages/$name"
        files+=("$packages/$name")
    done
    python3 tools/release.py notes --commit "$GITHUB_SHA" > "$packages/notes.md"
    existing=$(gh release view "$tag" --repo "$GITHUB_REPOSITORY" --json isDraft --jq .isDraft 2>/dev/null || true)
    # A rerun of an already-published commit must not mutate release assets.
    if [[ $existing == false ]]; then
        echo "The release already exists. Keeping its original packages."
    else
        if [[ $existing != true ]]; then
            gh release create "$tag" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "SARE $version" \
                --draft --notes-file "$packages/notes.md"
        fi
        gh release upload "$tag" --repo "$GITHUB_REPOSITORY" --clobber "${files[@]}"
        gh release edit "$tag" --repo "$GITHUB_REPOSITORY" --draft=false --latest
        announce
    fi
    name_version "$version" "$GITHUB_SHA"
}

announce() {
    [[ -n ${DISCORD_WEBHOOK_URL:-} ]] || return 0
    local base="https://github.com/$GITHUB_REPOSITORY/releases/download/$tag" message
    message=$(printf '%s\n' \
        "**SARE $version is out**" \
        "Client: [Windows installer]($base/SARE-Setup.exe) · [Windows ZIP]($base/SARE-windows-test.zip) · [Linux]($base/SARE-linux-test.zip)" \
        "Server: [Windows]($base/SARE-server-windows.zip) · [Linux]($base/SARE-server-linux.zip)" \
        "Release notes: https://github.com/$GITHUB_REPOSITORY/releases/tag/$tag")
    # An announcement failure must not fail an already-published release.
    jq -n --arg content "$message" '{content: $content, flags: 4}' |
        curl -fsS -X POST -H 'Content-Type: application/json' --data @- "$DISCORD_WEBHOOK_URL" ||
        echo "::warning::Discord announcement failed"
}

case ${1:-} in
    plan) plan ;;
    publish) publish "$2" ;;
    *) sed -n '2,6p' "$0" >&2; exit 2 ;;
esac
