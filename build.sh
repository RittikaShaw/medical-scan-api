#!/usr/bin/env bash
# Exit on error
set -e

echo "Installing system dependencies..."
# Update package list and install tesseract
apt-get update -qq
apt-get install -y tesseract-ocr tesseract-ocr-eng

# Verify tesseract installation
echo "Verifying Tesseract installation..."
tesseract --version

echo "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "Build completed successfully!"