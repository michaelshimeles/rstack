#!/bin/bash
# command adapter - hands the file to your own uploader
# Uses $IMAGE_UPLOAD_COMMAND, or boring-upload if it is installed.
# The command gets one file path and prints the public URL on its last line.
set -e

FILE="$1"
[[ -f "$FILE" ]] || { echo "Error: File not found: $FILE" >&2; exit 1; }

UPLOAD="${IMAGE_UPLOAD_COMMAND:-boring-upload}"
URL=$($UPLOAD "$FILE" | tail -n 1)
if [[ ! "$URL" =~ ^https?:// ]]; then
    echo "Error: $UPLOAD did not print a URL. Output: $URL" >&2
    exit 1
fi
echo "$URL"
