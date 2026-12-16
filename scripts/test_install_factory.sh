#!/bin/sh
# gate: offline
# Tests scripts/install-factory.sh (workflow-file spec R21) in a temporary HOME with fake
# harness folders and a local tarball of the working tree. No network.
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
fails=0
check() { if [ "$1" = 0 ]; then echo "ok: $2"; else echo "FAIL: $2"; fails=$((fails+1)); fi; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src/agent-skills-0123"
for s in spec-first-planning verifier-installer test-safety-net security-posture-audit \
         verification-skill-forge factory-conductor; do
  cp -R "$repo/$s" "$work/src/agent-skills-0123/$s"
done
tar -czf "$work/src.tar.gz" -C "$work/src" agent-skills-0123
if command -v sha256sum >/dev/null 2>&1; then sum=$(sha256sum "$work/src.tar.gz" | cut -d' ' -f1)
else sum=$(shasum -a 256 "$work/src.tar.gz" | cut -d' ' -f1); fi
pin=0123456789abcdef0123456789abcdef01234567

home="$work/home"
mkdir -p "$home/.claude" "$home/.agents" "$home/.codex" "$home/.continue"
git init -q -b main "$work/repo"
bin="$work/bin"; mkdir -p "$bin"
ln -s "$(command -v git)" "$bin/git"
printf '#!/bin/sh\nexit 0\n' > "$bin/gh"; chmod +x "$bin/gh"
ln -s "$(command -v python3)" "$bin/python3"
for t in sh mktemp cp rm mkdir tar gzip find head awk cut shasum sha256sum dirname; do
  p=$(command -v "$t" 2>/dev/null) && ln -s "$p" "$bin/$t" 2>/dev/null
done

out=$(cd "$work/repo" && env -i HOME="$home" PATH="$bin" FACTORY_TARBALL="$work/src.tar.gz" \
  FACTORY_PIN_COMMIT=$pin FACTORY_PIN_SHA256=$sum SKILL_CONTRACT_PATH="$home/.claude/skills" \
  sh "$repo/scripts/install-factory.sh" 2>&1); code=$?
check $code "the installer exits 0 with the right pins ($out)"
for h in .claude .agents .codex; do
  [ -f "$home/$h/skills/factory-conductor/SKILL.md" ]; check $? "installed into ~/$h/skills"
done
[ ! -e "$home/.continue/skills" ]; check $? "nothing is linked into ~/.continue"
echo "$out" | grep -qx "DOCTOR: ok"; check $? "doctor prints DOCTOR: ok"

out=$(cd "$work/repo" && env -i HOME="$home" PATH="$bin" FACTORY_TARBALL="$work/src.tar.gz" \
  FACTORY_PIN_COMMIT=$pin FACTORY_PIN_SHA256=0000"${sum#0000}"x sh "$repo/scripts/install-factory.sh" 2>&1); code=$?
[ $code = 2 ]; check $? "a changed sha256 is refused with exit 2"
echo "$out" | grep -q "REFUSED: sha256"; check $? "the refusal names the sha256"

rm -rf "$home/.claude/skills"
out=$(cd "$work/repo" && env -i HOME="$home" PATH="$bin" FACTORY_TARBALL="$work/src.tar.gz" \
  FACTORY_PIN_SHA256=$sum sh "$repo/scripts/install-factory.sh" 2>&1); code=$?
[ $code = 2 ] && [ ! -e "$home/.claude/skills" ]; check $? "no release pin: refused before anything is installed"

# The skill list comes from the tarball's plugin manifest when it has one.
mkdir -p "$work/src/agent-skills-0123/.claude-plugin"
cp -R "$repo/clean-code" "$work/src/agent-skills-0123/clean-code"
printf '{"name":"software-factory","skills":["./spec-first-planning","./verifier-installer","./test-safety-net","./security-posture-audit","./verification-skill-forge","./factory-conductor","./clean-code"]}\n' \
  > "$work/src/agent-skills-0123/.claude-plugin/plugin.json"
tar -czf "$work/m.tar.gz" -C "$work/src" agent-skills-0123
if command -v sha256sum >/dev/null 2>&1; then msum=$(sha256sum "$work/m.tar.gz" | cut -d' ' -f1)
else msum=$(shasum -a 256 "$work/m.tar.gz" | cut -d' ' -f1); fi
home2="$work/home2"; mkdir -p "$home2/.agents" "$home2/.claude/plugins/cache/dhanesh-agent-skills/software-factory"
out=$(cd "$work/repo" && env -i HOME="$home2" PATH="$bin" FACTORY_TARBALL="$work/m.tar.gz" \
  FACTORY_PIN_COMMIT=$pin FACTORY_PIN_SHA256=$msum SKILL_CONTRACT_PATH="$home2/.agents/skills" \
  sh "$repo/scripts/install-factory.sh" 2>&1); code=$?
check $code "a tarball with a plugin manifest installs (exit 0) ($out)"
[ -f "$home2/.agents/skills/clean-code/SKILL.md" ]; check $? "the manifest's extra skill is installed"
[ ! -e "$home2/.claude/skills" ]; check $? "~/.claude/skills is skipped when the plugin is installed"
echo "$out" | grep -q "^SKIPPED: $home2/.claude/skills"; check $? "the skip is reported"

printf '{"name":"software-factory","skills":["./clean-code"]}\n' \
  > "$work/src/agent-skills-0123/.claude-plugin/plugin.json"
tar -czf "$work/m2.tar.gz" -C "$work/src" agent-skills-0123
if command -v sha256sum >/dev/null 2>&1; then m2=$(sha256sum "$work/m2.tar.gz" | cut -d' ' -f1)
else m2=$(shasum -a 256 "$work/m2.tar.gz" | cut -d' ' -f1); fi
out=$(cd "$work/repo" && env -i HOME="$work/home3" PATH="$bin" FACTORY_TARBALL="$work/m2.tar.gz" \
  FACTORY_PIN_COMMIT=$pin FACTORY_PIN_SHA256=$m2 sh "$repo/scripts/install-factory.sh" 2>&1); code=$?
[ $code = 2 ]; check $? "a manifest that lacks a workflow skill is refused with exit 2"
echo "$out" | grep -q "lacks spec-first-planning"; check $? "the refusal names the missing skill"

if [ $fails = 0 ]; then echo "INSTALL_TEST: PASS"; exit 0; fi
echo "INSTALL_TEST: FAIL ($fails)"; exit 1
