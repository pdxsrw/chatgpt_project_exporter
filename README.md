# ChatGPT Project Exporter

**If you find this helpful, and want to support the effort:** https://buymeacoffee.com/pdxsrw

A cross-platform **Python + Selenium + Chrome** tool to export selected **ChatGPT Projects** and conversations to **JSON** files on **macOS** and **Windows**.

---

## Quick Start (Beginner Friendly)

### macOS (Quick Start)

1. Download this repo as a ZIP and extract it.
2. Open **Terminal**, then `cd` into the extracted folder.
3. Run:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 chatgpt_project_export.py
````

4. A **Chrome window opens**. Log into ChatGPT if needed.
5. Return to Terminal and press **Enter**.
6. Choose an export folder, then choose which Projects to export.

---

### Windows (Quick Start)

1. Download this repo as a ZIP and extract it.
2. Open **PowerShell**, then `cd` into the extracted folder.
3. Run:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python chatgpt_project_export.py
```

4. A **Chrome window opens**. Log into ChatGPT if needed.
5. Return to PowerShell and press **Enter**.
6. Choose an export folder, then choose which Projects to export.

> If PowerShell blocks activation scripts, see the FAQ section below.

---

## What this tool does

The script:

1. opens ChatGPT in **Google Chrome**
2. lets you **log in manually** (including Google sign-in / MFA)
3. enumerates your **ChatGPT Projects**
4. lets you select **which Projects** to export
5. lets you select the **top-level export folder**
6. exports each conversation as its own **`.json`** file

---

## What this tool does NOT do

* It is **not** an official API client.
* It does **not** guarantee long-term stability, because the ChatGPT web UI can change.
* It does **not** upload your data anywhere. Exports are written locally.

---

## Requirements

* **Python 3.10+**
* **Google Chrome**
* Internet access to load ChatGPT web

Optional but helpful:

* **Git** — only needed if you want to clone the repository instead of downloading a ZIP

---

## Get the project onto your computer

### Option A — Download ZIP (recommended for beginners)

1. Click **Code**
2. Click **Download ZIP**
3. Extract the ZIP
4. Open the extracted folder

You should see files like:

```text
chatgpt_project_export.py
README.md
requirements.txt
LICENSE
.gitignore
```

### Option B — Clone with Git

```bash
git clone https://github.com/YOUR_USERNAME/chatgpt_project_exporter.git
cd chatgpt_project_exporter
```

Replace `YOUR_USERNAME` with the repository owner.

---

## macOS Step-by-Step

### 1) Open Terminal

Open **Terminal** from:

* **Applications → Utilities → Terminal**

### 2) Change directory into the project folder

Tip: type `cd `, including the space, then drag the folder into Terminal.

Example:

```bash
cd /Users/YourName/Downloads/chatgpt_project_exporter
```

### 3) Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Your prompt often shows `(.venv)` after activation.

### 4) Install dependencies

```bash
pip install -r requirements.txt
```

### 5) Run the exporter

```bash
python3 chatgpt_project_export.py
```

### 6) Authenticate in Chrome

* Chrome opens using a dedicated Selenium profile folder: `chrome-selenium-profile/`
* If you are not logged in:

  * sign in normally
  * complete MFA if prompted
* Return to Terminal and press **Enter**

### 7) Choose output folder and projects

* Enter an export folder path, or press **Enter** for the default
* Choose projects by number, or type `all`

---

## Windows Step-by-Step

### 1) Open PowerShell

Open **Windows Terminal** or **PowerShell**.

### 2) Change directory into the project folder

Example:

```powershell
cd C:\Users\YourName\Downloads\chatgpt_project_exporter
```

### 3) Create and activate a virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

If activation is blocked, see the FAQ below.

### 4) Install dependencies

```powershell
pip install -r requirements.txt
```

### 5) Run the exporter

```powershell
python chatgpt_project_export.py
```

### 6) Authenticate in Chrome

* Chrome opens using a dedicated Selenium profile folder: `chrome-selenium-profile/`
* Log in normally, including Google sign-in or MFA if needed
* Return to PowerShell and press **Enter**

### 7) Choose output folder and projects

* Enter a folder path, for example: `C:\Users\YourName\Desktop\ChatGPT_Exports`
* Choose projects by number, or type `all`

---

## Where the exported files go

The script creates one folder per project, then one JSON file per conversation:

```text
<chosen_output_root>/
  Project_Name/
    _manifest.json
    Conversation_Title__<conversation_id>.json
```

### `_manifest.json`

Contains:

* project name
* project URL
* list of discovered conversation URLs

### Conversation JSON files

Each file contains:

* conversation ID
* conversation URL
* title
* project name
* extracted messages (`role`, `text`)

---

## Common errors and fixes

| Symptom / Error                                                     | Likely Cause                                              | Fix                                                                                   |
| ------------------------------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| `python` or `python3` not found                                     | Python is not installed or not in PATH                    | Install Python 3.10+ and reopen Terminal / PowerShell                                 |
| `No module named 'selenium'`                                        | Dependencies were not installed in the active environment | Activate `.venv`, then run `pip install -r requirements.txt`                          |
| Chrome opens then immediately closes / `SessionNotCreatedException` | Chrome/driver issue, profile conflict, or blocked startup | Use the dedicated profile folder and check `chromedriver.log`                         |
| Script finds **0 projects**                                         | ChatGPT UI changed or projects are not visible            | Confirm you are logged in, scroll the UI, or update project link selectors            |
| Script finds **0 conversations** in a project                       | UI changed or items did not fully load                    | Increase scroll loops or update conversation selectors                                |
| PowerShell says scripts are disabled                                | ExecutionPolicy blocks activation scripts                 | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again |
| Password/token paste shows nothing                                  | Secure prompt hides input                                 | Paste anyway and press **Enter**                                                      |
| Exports seem incomplete for long conversations                      | Lazy loading or virtualization                            | Let the page load longer, rerun, or adjust scrolling logic                            |

---

## FAQ

### Do I need a ChatGPT API key?

No. This script automates the **web UI** in Chrome. It does not use the API.

### Will Google login (“Continue with Google”) work?

Yes. The script opens Chrome and you complete login manually. The session is saved in `chrome-selenium-profile/`.

### Why does it create `chrome-selenium-profile/`?

That folder stores a dedicated Chrome profile used by Selenium so it does not interfere with your normal Chrome profile.
If you delete it, you will likely need to log in again.

### PowerShell says scripts are disabled. What do I do?

Run this in the same PowerShell window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate again:

```powershell
.venv\Scripts\Activate.ps1
```

This only affects the current PowerShell process.

### Where is the exported data written?

Wherever you choose as the export folder. If you press **Enter**, it defaults to:

```text
ChatGPT_Export
```

inside the repository folder.

### Why does nothing show when I paste a token or password in Terminal?

Secure prompts hide input. No dots or stars will appear. Paste anyway and press **Enter**.

### Will this work forever?

Maybe not. ChatGPT is a dynamic web app. If the UI changes, selectors may need updates.

### Is my data uploaded anywhere?

No. The script writes files locally. It does not send exports to any server.

---

## Security and privacy notes

Do not commit or share:

* `chrome-selenium-profile/`
* exported JSON files
* `chromedriver.log`
* `.venv/`

These are already excluded by `.gitignore`.

---

## License

MIT

```
```
