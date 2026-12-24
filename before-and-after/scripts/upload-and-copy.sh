#!/bin/bash
# upload-and-copy.sh - Upload images via pluggable storage adapters
# Usage: ./upload-and-copy.sh <before.png> <after.png> [--markdown]
#
# Options:
#   --markdown    Generate PR markdown table and copy to clipboard
#
# Uploader, first match wins:
#   IMAGE_ADAPTER=blob     needs BLOB_UPLOAD_URL
#   IMAGE_UPLOAD_COMMAND   any command that takes one file and prints its URL
#   boring-upload          used if it is installed
#
# Examples:
#   ./upload-and-copy.sh before.png after.png
#   ./upload-and-copy.sh before.png after.png --markdown

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADAPTERS_DIR="$SCRIPT_DIR/adapters"

if [[ -z "$IMAGE_ADAPTER" ]]; then
    if [[ -n "$IMAGE_UPLOAD_COMMAND" ]] || command -v boring-upload &> /dev/null; then
        IMAGE_ADAPTER=command
    else
        echo "Error: No image uploader. Set IMAGE_UPLOAD_COMMAND to a command that takes a file and prints its public URL." >&2
        exit 1
    fi
fi

BEFORE_FILE="$1"
AFTER_FILE="$2"
shift 2 2>/dev/null || true

MARKDOWN_MODE=false

# Parse options
while [[ $# -gt 0 ]]; do
    case $1 in
        --markdown)
            MARKDOWN_MODE=true
            shift
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Validate inputs
if [[ -z "$BEFORE_FILE" || -z "$AFTER_FILE" ]]; then
    echo "Usage: $0 <before.png> <after.png> [--markdown]"
    echo ""
    echo "Uses IMAGE_UPLOAD_COMMAND, or boring-upload if it is installed."
    exit 1
fi

if [[ ! -f "$BEFORE_FILE" ]]; then
    echo "Error: Before file not found: $BEFORE_FILE"
    exit 1
fi

if [[ ! -f "$AFTER_FILE" ]]; then
    echo "Error: After file not found: $AFTER_FILE"
    exit 1
fi

# Validate adapter exists
ADAPTER_SCRIPT="$ADAPTERS_DIR/$IMAGE_ADAPTER.sh"
if [[ ! -f "$ADAPTER_SCRIPT" ]]; then
    echo "Error: Unknown adapter: $IMAGE_ADAPTER"
    echo ""
    echo "Available adapters:"
    for adapter in "$ADAPTERS_DIR"/*.sh; do
        name=$(basename "$adapter" .sh)
        echo "  - $name"
    done
    exit 1
fi

# Upload function using adapter
upload_file() {
    local file="$1"
    local filename=$(basename "$file")

    echo "Uploading: $filename (via $IMAGE_ADAPTER)" >&2

    # Call the adapter script
    "$ADAPTER_SCRIPT" "$file"
}

# Upload both files
echo "=== Uploading Screenshots ==="
BEFORE_URL=$(upload_file "$BEFORE_FILE")
AFTER_URL=$(upload_file "$AFTER_FILE")

echo ""
echo "Before URL: $BEFORE_URL"
echo "After URL: $AFTER_URL"
echo ""

# A PR with broken images is worse than an error here.
for url in "$BEFORE_URL" "$AFTER_URL"; do
    # Follow redirects, and check the type: a login page also answers 200.
    got=$(curl -sL -o /dev/null -w '%{http_code} %{content_type}' "$url" || true)
    if [[ "$got" != "200 image/"* ]]; then
        echo "Error: $url does not load as an image (got: $got). Do not put it in the PR." >&2
        exit 1
    fi
done

if [[ "$MARKDOWN_MODE" == "true" ]]; then
    # Generate PR markdown table (centered alignment for GitHub)
    MARKDOWN="| Before | After |
|:------:|:-----:|
| ![Before]($BEFORE_URL) | ![After]($AFTER_URL) |"

    echo "=== PR Markdown Table ==="
    echo "$MARKDOWN"
    echo ""

    # Copy to clipboard (macOS)
    if command -v pbcopy &> /dev/null; then
        echo "$MARKDOWN" | pbcopy
        echo "Markdown table copied to clipboard!"
    elif command -v xclip &> /dev/null; then
        echo "$MARKDOWN" | xclip -selection clipboard
        echo "Markdown table copied to clipboard!"
    else
        echo "(clipboard copy not available - install pbcopy or xclip)"
    fi
else
    # Copy URLs to clipboard
    URLS="Before: $BEFORE_URL
After: $AFTER_URL"

    if command -v pbcopy &> /dev/null; then
        echo "$URLS" | pbcopy
        echo "URLs copied to clipboard!"
    elif command -v xclip &> /dev/null; then
        echo "$URLS" | xclip -selection clipboard
        echo "URLs copied to clipboard!"
    else
        echo "(clipboard copy not available - install pbcopy or xclip)"
    fi
fi
