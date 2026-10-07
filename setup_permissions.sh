#!/usr/bin/env bash

# CURRENT DOES NOT WORK b/c carc does not have setfacl ... setfacl: /project2/xiangren_1987/44: Operation not supported

set -euo pipefail

folder="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# add other peoples info here
members=(ranader)

# ... validate every username before changing permissions
for member in "${members[@]}"; do
    if ! id "$member" >/dev/null 2>&1; then
        printf 'ERROR: Unknown username: %s\n' "$member" >&2
        exit 1
    fi
done

printf '\nTarget folder: %s\n' "$folder"
printf '\n=== BEFORE ===\n'
getfacl -p "$folder"

chmod 2700 "$folder"
setfacl -m u::rwx,g::---,o::--- "$folder"
setfacl -m d:u::rwx,d:g::---,d:o::--- "$folder"
printf '\nRestricted general group and other-user access.\n'

for member in "${members[@]}"; do
    setfacl -m "u:${member}:rwx,d:u:${member}:rwx" "$folder"
    printf 'Granted access: %s (folder + defaults for new contents)\n' "$member"
done

printf '\n=== AFTER ===\n'
getfacl -p "$folder"

printf '\nFinished successfully.\n'