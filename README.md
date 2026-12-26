# FitGirl Link Grabber

A simple Windows desktop app that unlocks **FuckingFast** direct download links from FitGirl repack pages so you can paste them straight into **JDownloader 2** and download at your full internet speed.

![FitGirl Link Grabber Preview](assets/screenshots/preview_loaded.png)

## Download

Click **`FitGirlLinkGrabber.exe`** in the file list above, then click **Download raw file** — no Python or setup required.

## Why Use This?

- **Full download speed:** Grab direct links in bulk and let JDownloader download multiple parts and chunks at once.
- **Pick only what you need:** Check or uncheck files before grabbing, or click **Required Only** to skip optional language packs and bonus content.
- **Clean, simple workflow:** No command line or manual link-copying needed.
- **Live progress & retry:** Track each file's status and retry only failed links in one click.
- **Ready for JDownloader:** Copy all direct links to your clipboard or save them as a `.txt` file.

## How to Use

1. **Open `FitGirlLinkGrabber.exe`** (Windows 10/11).
2. **Paste a FitGirl game page URL** into the top bar and click **Fetch Links**.
3. **Choose your files** using the checkboxes (or click **Required Only** to skip optional packs), then click **Grab Direct Links**.
   - A browser window will open automatically to unlock the links. If a verification checkbox appears, click it in the browser window and the app will continue automatically.
4. **Click Copy** (or **Save .txt**) and paste the links into **JDownloader 2**'s LinkGrabber to start downloading at full speed.

## Requirements

- Windows 10 or Windows 11
- A Chromium-based browser installed (Microsoft Edge, Google Chrome, or Brave)
- [JDownloader 2](https://jdownloader.org/) (recommended for fast multi-connection downloading)

## Good to Know

- **Paste links soon:** Direct `dl.fuckingfast.co` links expire after a few hours, so add them to JDownloader right after grabbing.
- **Windows SmartScreen:** Because the `.exe` is not code-signed, Windows may show a *"Windows protected your PC"* warning the first time you run it. Click **More info → Run anyway** (or inspect and run the source code in `src/`).

## Disclaimer

This tool is provided for educational and personal convenience purposes only. Users are responsible for complying with applicable laws and website terms of service.
