#!/bin/sh
set -eu
# On the VPS only: return resume to the retained static site.
# Fitness and persistent databases are retained.
docker stop resume-x9djqmq7wifzcut1yhdy5px5
docker stop toby-webapps-resume-1
route=/data/coolify/proxy/dynamic/toby-resume-webapp.yaml
backup=/opt/toby-webapps/backups/resume-route-disabled-$(date -u +%Y%m%dT%H%M%SZ).yaml
if [ -f "$route" ]; then sudo mv "$route" "$backup"; fi
docker start aibu5mqtd5k18libilz53bv8-114934882460
curl --fail --silent --show-error https://tobyleons.xyz/ -o /dev/null
printf '%s\n' 'Resume rolled back to static. Fitness and database files retained.'
