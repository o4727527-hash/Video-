#!/bin/bash
# commit the end of a failed job's log so it can be read in the repo
mkdir -p omar_shorts/tests
tail -n 40 log.txt > "omar_shorts/tests/error-$1.txt"
git config user.name "omar-bot"; git config user.email "omar-bot@users.noreply.github.com"
git add omar_shorts/tests && git commit -qm "omar error log: $1"
for i in 1 2 3 4 5; do git pull -q --rebase -X theirs origin main && git push -q && break; sleep 7; done
