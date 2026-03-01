# ChatGPT Project Exporter
# If you find this helpful, and want to support the effort: https://buymeacoffee.com/pdxsrw
# If not, no worries.

A cross-platform Python script that uses Selenium + Chrome to export ChatGPT project conversations to JSON files.

## Features

- Works on **macOS** and **Windows**
- Uses a **dedicated Selenium Chrome profile**
- Lets the user:
  - log in manually
  - choose the **top-level export folder**
  - choose **which projects to export**
- Exports one JSON file per conversation
- Writes a `_manifest.json` file per project

## Important limitations

This tool automates the ChatGPT web UI. Because the site is dynamic, selectors may need to be updated if the UI changes.

This is a best-effort browser automation script, not an official API client.

## Requirements

- Python **3.10+**
- Google Chrome installed
- Selenium

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/chatgpt-project-exporter.git
cd chatgpt-project-exporter
