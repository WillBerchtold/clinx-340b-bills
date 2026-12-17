#!/bin/sh
# One alert per job, kept in one GitHub issue, closed again by the next run that passes.
#
#   sh tools/alert.sh open  "<title>" <file holding the text>
#   sh tools/alert.sh close "<title>" "<one line saying why>"
#
# Its issues are the open issues opened by the GitHub Actions bot whose title starts with <title>,
# so older ones named "<title> on <day>" are its issues too. A person's own issue is never touched.
# open: adds the text as a comment on the newest of them, or opens one when there is none.
# close: comments the line on each of them and closes it.
# GH_TOKEN and GH_REPO come from the environment.
set -eu
what="$1"
TITLE="$2"
export TITLE
ours() {
  # shellcheck disable=SC2016 # $ENV is jq's, not the shell's
  gh issue list --state open --limit 200 --json number,title,author \
    --jq '[.[] | select(.author.login == "app/github-actions" and (.title | startswith($ENV.TITLE))) | .number] | sort | reverse | .[]'
}
numbers="$(ours)" # when GitHub does not answer, the script stops here: no second issue, no false "nothing to close"
case "$what" in
  open)
    newest="$(echo "$numbers" | head -n 1)"
    if [ -n "$newest" ]; then gh issue comment "$newest" --body-file "$3"; else gh issue create --title "$TITLE" --body-file "$3"; fi ;;
  close)
    if [ -z "$numbers" ]; then echo "No open issue titled \"$TITLE\"; nothing to close."; exit 0; fi
    for number in $numbers; do gh issue comment "$number" --body "$3"; gh issue close "$number"; done ;;
  *) echo "usage: sh tools/alert.sh open|close <title> <text file | line>" >&2; exit 2 ;;
esac
