#!/bin/sh
set -eu
# On the VPS only. The original static container must still be running.
# Removes only the new resume route, retaining fitness and both databases.
route=/data/coolify/proxy/dynamic/toby-resume-webapp.yaml
backup=/opt/toby-webapps/backups/resume-route-disabled-$(date -u +%Y%m%dT%H%M%SZ).yaml
if [ -f "$route" ]; then sudo mv "$route" "$backup"; fi
curl --fail --silent --show-error https://tobyleons.xyz/ -o /dev/null
printf '%s\n' 'Resume routing rolled back. Fitness and database files retained.'
