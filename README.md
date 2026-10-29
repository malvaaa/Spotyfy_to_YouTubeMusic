# Spotify to YouTube Music Converter 🎵 ➜ ▶️

A powerful, local, and private Python application to transfer your entire Spotify music library (Playlists, Liked Songs, Albums, and Artists) directly to YouTube Music.

Featuring a modern dark-themed web interface, multi-threaded fuzzy matching, and direct synchronization to your official YouTube Music **Liked Music** library.

**No Developer API Keys Required!** Everything runs locally on your machine using authenticated browser sessions with your existing accounts.

---

## ✨ Features

- **Transfer Everything:** Supports Spotify **Playlists**, **Liked Songs**, **Albums**, and **Artist Top Tracks**.
- **Direct Liked Songs Sync:** Add Spotify Liked Songs directly into YouTube Music's official **Liked Music** section (preserving chronological order: oldest to newest), with an optional backup playlist.
- **Modern Web Interface:** Clean, dark-mode GUI built with [FastHTML](https://fastht.ml/) and PicoCSS.
- **Smart Song Matching:** Fast multi-threaded search using fuzzy string matching ([thefuzz](https://github.com/seatgeek/thefuzz)) to accurately find songs and music videos.
- **Interactive Review & Rematch:** Preview matched titles and artists before importing. Rematch individual tracks with the `↻` button or deselect any unwanted items.
- **Large Playlist Chunking:** Automatically breaks large playlists into batches of 50 tracks to prevent request timeouts and payload limits.
- **100% Private & Local:** All cookies, session data, and library information remain strictly on your computer. Nothing is ever sent to third-party servers.

---

## ⚠️ Important: First-Time Setup & Authentication

> [!IMPORTANT]
> ### 🇬🇧 First-Time Login & Security Verification
> When you launch the application for the first time and click **Start Migration**, an automated Chrome window will open.
>
> 1. Log in to your **Spotify** account and your **Google / YouTube Music** account.
> 2. If Google or Spotify prompts you for security verification (**CAPTCHA**, SMS confirmation, 2-Factor Authentication, or a *"Verify it's you"* prompt), **complete all security checks inside that browser window**.
> 3. **Once you have completed the login and passed all checks, close the application and start it again (`python gui.py`)**:
>    - The login credentials and cookies will be securely saved in the local browser profile.
>    - On the restart, the application will connect automatically without requiring you to log in again.
>
> ---
>
> ### 🇮🇹 Autenticazione e Controlli di Sicurezza al Primo Avvio
> Quando avvii l'applicazione per la prima volta e clicchi su **Start Migration**, si aprirà una finestra di Google Chrome:
>
> 1. Effettua l'accesso sia al tuo account **Spotify** che al tuo account **Google / YouTube Music**.
> 2. Se Google o Spotify richiedono controlli di sicurezza (**CAPTCHA**, codice SMS, autenticazione a due fattori o schermate *"Verifica che sia tu"*), **completa tutti i controlli direttamente all'interno di quella finestra del browser**.
> 3. **Una volta effettuato l'accesso e superati i controlli, chiudi l'applicazione dal terminale e falla ripartire (`python gui.py`)**:
>    - La sessione rimarrà salvata nella cartella del profilo locale del browser.
>    - Al riavvio successivo, l'autenticazione avverrà automaticamente e non sarà più necessario effettuare il login.

---

## 📋 Prerequisites

- **Python 3.10+** (Python 3.11, 3.12, or 3.13 supported)
- **Google Chrome** installed on your system
- A **Spotify** account
- A **YouTube Music** (Google) account

---

## 🚀 Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/malvaaa/Spotyfy_to_YouTubeMusic.git
   cd Spotyfy_to_YouTubeMusic
   ```

2. **Create a virtual environment (optional but recommended):**
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

---

## 💻 Usage

1. **Start the application:**
   ```bash
   python gui.py
   ```

2. **Open the Web Interface:**
   Navigate in your browser to:
   ```
   http://localhost:5001
   ```

3. **Authorize Accounts:**
   - Click **Start Migration ➜**.
   - A Chrome window will open. Log into both Spotify and Google/YouTube Music.
   - Complete any verification/CAPTCHA checks.
   - If this is your first time, close the terminal process (`Ctrl + C`) and re-run `python gui.py`.

4. **Select Items from Your Library:**
   - Your Spotify library (Playlists, Liked Songs, Albums, Artists) will appear on the dashboard.
   - Use the live search bar to filter by name.
   - Click on any collection to open the track viewer.

5. **Match & Review:**
   - Click **Fetch All YouTube Equivalents 🚀** to start the parallel search.
   - Review the matched YouTube tracks.
   - If a song matched incorrectly, click the `↻` button next to it to pick the next best alternative.
   - Use checkboxes to select or deselect specific songs.

6. **Create Playlist or Add to Liked Music:**
   - For **Liked Songs**: Click **Add Tracks to Liked Music ❤️** (optionally check the box to also create a standard backup playlist).
   - For **Playlists / Albums / Artists**: Enter a title and description, then click **Create Playlist on YouTube Music 🚀**.
   - Your songs will be transferred immediately!

---

## 🔒 Privacy & Safety

This project is built with privacy as top priority:
- All authentication is performed locally in an instance of Chrome controlled by `undetected-chromedriver`.
- The `.gitignore` is pre-configured to ensure that personal data is **never committed to Git**:
  - `webdriver_profile*/` (Browser session and profile cache)
  - `spotify_auth.json` (Temporary Spotify access tokens)
  - `yt_headers.json` (Temporary YouTube Music headers)
  - `.sesskey` (Local FastHTML session key)
- No analytics, telemetry, or remote servers are involved.

---

## 🛠️ Troubleshooting & FAQ

#### Q: The browser opens and closes immediately, or gives a Chrome version mismatch error.
**A:** Make sure Google Chrome is updated to the latest version. In `gui.py`, Chrome initialization uses `undetected-chromedriver`. If you encounter driver compatibility issues, verify your installed Chrome version (e.g. via `chrome://settings/help`) and adjust the `version_main` in `gui.py` if necessary.

#### Q: ModuleNotFoundError: No module named 'distutils'
**A:** Modern Python versions (Python 3.12+) removed the legacy `distutils` package. Run:
```bash
pip install setuptools
```

#### Q: The library cannot load or Spotify gives an error.
**A:** 
1. Make sure your Spotify account language is set to **English** in the Spotify web settings (the scraper inspects localized UI selectors).
2. If tokens have expired, simply restart the app (`python gui.py`) to generate fresh session tokens.

---

## 📦 Dependencies

- [python-fasthtml](https://fastht.ml/) - Fast, modern web framework in Python
- [ytmusicapi](https://github.com/sigma67/ytmusicapi) - Unofficial YouTube Music API
- [undetected-chromedriver](https://github.com/ultrafunkamsterdam/undetected-chromedriver) - Automated Chrome browser controller
- [thefuzz](https://github.com/seatgeek/thefuzz) - Fuzzy string matching
- [requests](https://requests.readthedocs.io/) - HTTP requests library
- [setuptools](https://github.com/pypa/setuptools) - Python package utilities

---

## 📄 License

Distributed under the [Apache License 2.0](LICENSE).
