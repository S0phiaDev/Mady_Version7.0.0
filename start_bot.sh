#!/bin/bash
# Mady Bot Deployment Script
# Version: 7.0.0

set -e  # Exit on error

echo "================================================"
echo "  🤖 Mady Bot v7.0 - Deployment Script"
echo "================================================"
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if running as root
if [[ $EUID -eq 0 ]]; then
   echo -e "${YELLOW}Warning: Running as root. Consider using a non-root user.${NC}"
fi

# Check Python version
echo "📋 Checking Python version..."
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
REQUIRED_VERSION="3.8"

if python3 -c "import sys; exit(0 if sys.version_info >= (3, 8) else 1)"; then
    echo -e "${GREEN}✓ Python $PYTHON_VERSION detected${NC}"
else
    echo -e "${RED}✗ Python 3.8+ required. Current: $PYTHON_VERSION${NC}"
    exit 1
fi

# Check if .env exists
echo ""
echo "📋 Checking configuration..."
if [ ! -f .env ]; then
    echo -e "${YELLOW}⚠ .env file not found!${NC}"
    echo "Creating from .env.example..."
    cp .env.example .env
    echo -e "${YELLOW}Please edit .env and add your BOT_TOKEN${NC}"
    exit 1
fi

# Check if BOT_TOKEN is set
if ! grep -q "BOT_TOKEN=.*[a-zA-Z0-9]" .env; then
    echo -e "${RED}✗ BOT_TOKEN not set in .env file${NC}"
    echo "Please edit .env and add your Telegram Bot Token"
    exit 1
fi
echo -e "${GREEN}✓ Configuration file found${NC}"

# Create logs directory
echo ""
echo "📁 Creating directories..."
mkdir -p logs
echo -e "${GREEN}✓ Logs directory created${NC}"

# Install/upgrade pip
echo ""
echo "📦 Checking dependencies..."
python3 -m pip install --upgrade pip --quiet

# Install requirements
if [ -f requirements.txt ]; then
    echo "Installing Python packages..."
    pip install -q -r requirements.txt
    echo -e "${GREEN}✓ Dependencies installed${NC}"
else
    echo -e "${RED}✗ requirements.txt not found${NC}"
    exit 1
fi

# Check main.py exists
echo ""
echo "📋 Checking bot files..."
if [ ! -f main.py ]; then
    echo -e "${RED}✗ main.py not found${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Bot files verified${NC}"

# Check gateway files
GATEWAY_COUNT=$(find gates/ -name "*.py" -type f | wc -l)
echo -e "${GREEN}✓ Found $GATEWAY_COUNT gateway files${NC}"

echo ""
echo "================================================"
echo -e "${GREEN}✓ Setup Complete!${NC}"
echo "================================================"
echo ""
echo "🚀 Starting Mady Bot..."
echo "   Press Ctrl+C to stop"
echo ""

# Run the bot
python3 main.py
