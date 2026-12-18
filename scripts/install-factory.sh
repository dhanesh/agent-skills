#!/bin/sh
# Install the factory skills and the workflow tool for every agent harness on this machine
# (workflow-file spec R21). POSIX sh, so it runs as:
#
#   curl -fsSL https://raw.githubusercontent.com/dhanesh/agent-skills/<commit>/scripts/install-factory.sh | sh
#
# Before it runs anything from the download, it checks the tarball of the pinned commit
# against the pinned sha256, and refuses on any difference. It copies the factory skills
# into the skills folder of each harness it finds (never one alone), never links into
# ~/.continue, and ends with `workflow.py doctor`.
#
# The skill list comes from the tarball's .claude-plugin/plugin.json when it has one, so the
# installer and the software-factory plugin install the same skills. A tarball with no
# manifest uses the built-in list. For Claude Code the plugin is the main path, because it
# updates itself: when ~/.claude already holds the software-factory plugin, ~/.claude/skills
# is skipped, so that no skill loads twice.
#
# Overrides, for tests and for a mirror: FACTORY_TARBALL=<local file> reads the tarball from
# disk in place of the download; FACTORY_PIN_COMMIT and FACTORY_PIN_SHA256 replace the pins.
# Exit 0 when doctor prints DOCTOR: ok, 1 when it does not, 2 on a refusal.
set -eu

PIN_COMMIT="${FACTORY_PIN_COMMIT:-UNRELEASED}"
PIN_SHA256="${FACTORY_PIN_SHA256:-UNRELEASED}"
# The skills the feature-unattended template needs. The manifest list must hold all of them.
REQUIRED="spec-first-planning verifier-installer test-safety-net security-posture-audit verification-skill-forge factory-conductor"
SKILLS="$REQUIRED"

refuse() { echo "install-factory: REFUSED: $*" >&2; exit 2; }

[ "$PIN_COMMIT" != UNRELEASED ] && [ "$PIN_SHA256" != UNRELEASED ] ||
  refuse "this copy has no release pin; use the script from a release commit"
case "$PIN_COMMIT" in *[!0-9a-f]*|"") refuse "pinned commit is not a hex sha: $PIN_COMMIT";; esac
[ "${#PIN_COMMIT}" -eq 40 ] || refuse "pinned commit must be the full 40-character sha"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tarball="$work/src.tar.gz"
if [ -n "${FACTORY_TARBALL:-}" ]; then
  cp "$FACTORY_TARBALL" "$tarball"
else
  curl -fsSL "https://codeload.github.com/dhanesh/agent-skills/tar.gz/$PIN_COMMIT" -o "$tarball" ||
    refuse "download of $PIN_COMMIT failed"
fi
got=$(sha256 "$tarball")
[ "$got" = "$PIN_SHA256" ] || refuse "sha256 $got is not the pinned $PIN_SHA256"

mkdir "$work/src"
tar -xzf "$tarball" -C "$work/src"
src=$(find "$work/src" -mindepth 1 -maxdepth 1 -type d | head -1)
[ -n "$src" ] || refuse "the tarball holds no top folder"
py=$(command -v python3 || command -v python || true)
[ -n "$py" ] || refuse "no python3 for the skill list and workflow.py doctor"

manifest="$src/.claude-plugin/plugin.json"
if [ -f "$manifest" ]; then
  SKILLS=$("$py" -I -c 'import json, re, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
names = [e[2:].rstrip("/") for e in d.get("skills") or [] if isinstance(e, str) and e.startswith("./")]
bad = [n for n in names if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", n)]
if bad or not names:
    sys.exit("bad skill entries: %r" % (bad or names))
print(" ".join(names))' "$manifest") || refuse "the tarball's .claude-plugin/plugin.json has no usable skills list"
  for r in $REQUIRED; do
    case " $SKILLS " in *" $r "*) ;; *) refuse "the plugin manifest lacks $r, which the workflow needs";; esac
  done
fi
for s in $SKILLS; do
  [ -f "$src/$s/SKILL.md" ] || refuse "the tarball has no $s/SKILL.md"
done

# Every harness folder that exists gets a skills folder of its own. ~/.continue is never
# a target: it reads skills from its own config, and a link there has broken it before.
targets=""
plugin_installed=""
for d in "$HOME"/.claude/plugins/cache/*/software-factory; do
  [ -d "$d" ] && plugin_installed=yes
done
for h in "$HOME/.claude" "$HOME/.agents" "$HOME/.codex" "$HOME/.gemini" "$HOME/.cursor" \
         "$HOME/.config/opencode"; do
  [ -d "$h" ] || continue
  if [ "$h" = "$HOME/.claude" ] && [ -n "$plugin_installed" ]; then
    echo "SKIPPED: $h/skills (the software-factory plugin is installed there and updates itself)"
    continue
  fi
  targets="$targets $h/skills"
done
[ -n "$targets" ] || refuse "no agent harness folder to install into under $HOME"

for t in $targets; do
  case "$t" in "$HOME/.continue"*) continue;; esac
  mkdir -p "$t"
  for s in $SKILLS; do
    rm -rf "${t:?}/$s"
    cp -R "$src/$s" "$t/$s"
  done
  echo "INSTALLED: $t ($SKILLS)"
  [ "$t" = "$HOME/.claude/skills" ] &&
    echo "NOTE: for Claude Code, the plugin updates itself: /plugin install software-factory --marketplace dhanesh/agent-skills"
done

first=$(echo "$targets" | awk '{print $1}')
if "$py" "$first/spec-first-planning/assets/workflow.py" doctor --root "$PWD"; then
  exit 0
fi
exit 1
