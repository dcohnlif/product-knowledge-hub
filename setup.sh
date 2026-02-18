#!/usr/bin/env bash
# =============================================================================
# Product Knowledge Hub - Setup Script (Unix)
# =============================================================================
# This script initializes product.yaml from the example template (if needed)
# and then runs the interactive setup wizard.
#
# Usage: ./setup.sh
# =============================================================================

set -e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if product.yaml exists
if [ ! -f "$SCRIPT_DIR/product.yaml" ]; then
    if [ -f "$SCRIPT_DIR/product.yaml.example" ]; then
        echo -e "${YELLOW}Creating product.yaml from example template...${NC}"
        cp "$SCRIPT_DIR/product.yaml.example" "$SCRIPT_DIR/product.yaml"
        echo -e "${GREEN}Created product.yaml${NC}"
        echo ""
    else
        echo -e "${RED}Error: product.yaml.example not found${NC}"
        echo "Please ensure you have the complete repository."
        exit 1
    fi
fi

# Run the Python wizard
exec python3 "$SCRIPT_DIR/scripts/setup_wizard.py" "$@"
