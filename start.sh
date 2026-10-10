#!/bin/bash

# ═══════════════════════════════════════════════════════════════
# AgriTech Disease Monitoring Dashboard - Startup Script
# Store & Forward IoT Architecture
# ═══════════════════════════════════════════════════════════════

clear

echo "╔══════════════════════════════════════════════════════════╗"
echo "║      AgriTech Disease Monitoring Dashboard               ║"
echo "║      Store & Forward IoT Architecture                    ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    if ! command -v python &> /dev/null; then
        echo -e "${RED}[ERROR]${NC} Python is not installed."
        echo "Please install Python 3.8+ from https://python.org"
        exit 1
    else
        PYTHON_CMD="python"
    fi
else
    PYTHON_CMD="python3"
fi

echo -e "${GREEN}[1/3]${NC} Python found:"
$PYTHON_CMD --version
echo ""

# Install dependencies
echo -e "${GREEN}[2/3]${NC} Installing dependencies from requirements.txt..."
pip3 install -r requirements.txt > /dev/null 2>&1 || pip install -r requirements.txt > /dev/null 2>&1
if [ $? -ne 0 ]; then
    echo -e "${RED}[ERROR]${NC} Failed to install dependencies."
    exit 1
fi
echo -e "${GREEN}[OK]${NC} Dependencies installed."
echo ""

# Initialize database and start server
echo -e "${GREEN}[3/3]${NC} Starting Flask server..."
echo ""
echo "-----------------------------------------------"
echo "  Dashboard URL: http://localhost:5000"
echo "  API Endpoint:  http://localhost:5000/api/disease-log"
echo "-----------------------------------------------"
echo ""
echo "Press Ctrl+C to stop the server."
echo ""

# Open browser after short delay (macOS or Linux)
(
    sleep 3
    if command -v open &> /dev/null; then
        open http://localhost:5000  # macOS
    elif command -v xdg-open &> /dev/null; then
        xdg-open http://localhost:5000  # Linux
    fi
) &

# Start the Flask application
$PYTHON_CMD app.py

# Keep window open if server crashes
echo ""
echo "Server stopped."
read -p "Press Enter to exit..."
