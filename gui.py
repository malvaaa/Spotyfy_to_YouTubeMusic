import os
from fasthtml.common import *
import undetected_chromedriver as uc

# --- FIX AUTOMATICO VERSIONE CHROME (155) ---
_orig_chrome_init = uc.Chrome.__init__
def _patched_chrome_init(self, *args, **kwargs):
    kwargs.setdefault("version_main", 155)
    return _orig_chrome_init(self, *args, **kwargs)
uc.Chrome.__init__ = _patched_chrome_init
# --------------------------------------------

from src.spotify import SpotifyManager
from src.yt_music import YT_Music
import threading
import concurrent.futures
from dataclasses import dataclass
from urllib.parse import quote, urlencode

# Load Custom Stylesheet
css_path = os.path.join(os.path.dirname(__file__), 'styles.css')
custom_css = None
if os.path.exists(css_path):
    with open(css_path, 'r', encoding='utf-8') as f:
        custom_css = Style(f.read())

picolink = Link(rel="stylesheet", href="https://cdn.jsdelivr.net/npm/@picocss/pico@latest/css/pico.min.css")
icon_link = Link(rel="stylesheet", href="https://www.nerdfonts.com/assets/css/webfont.css")
meta_viewport = Meta(name="viewport", content="width=device-width, initial-scale=1")

hdrs = [meta_viewport, picolink, icon_link]
if custom_css:
    hdrs.append(custom_css)

app, rt = fast_app(debug=True, hdrs=tuple(hdrs), htmlkw={'data-theme': 'dark'})

# Clean up stale session files on startup so Chrome always opens cleanly to verify & extract fresh keys
for cache_file in ['spotify_auth.json', 'yt_headers.json']:
    if os.path.exists(cache_file):
        try:
            os.remove(cache_file)
        except Exception:
            pass

user_confirm_login_spot = is_initialized = is_starting = False
login_statuses = {
    "status": None,
    "type": None
}
spot = yt = None
loaded_library = False
current_playlist_title = None
current_uri_type = None
like_task = {
    "active": False,
    "done": 0,
    "total": 0,
    "completed": False,
    "error": None,
    "backup_created": False
}
old_playlist = []
new_playlist = {"title": "", "desc": "", "items": []}


def start_sess():
    global login_statuses, spot, yt, is_initialized, is_starting
    try:
        spot = SpotifyManager()
        yt = YT_Music()
        login_statuses["status"] = True
        login_statuses["type"] = None
        is_initialized = True
    except Exception as e:
        print(f"Error initializing session: {e}")
    finally:
        is_starting = False


def app_header(show_library_btn=True):
    return Header(
        A(
            Div("♫", cls="brand-badge"),
            H1(
                Span("Spotify", cls="brand-spot"),
                Span("➜", cls="brand-arrow"),
                Span("YouTube Music", cls="brand-ytm"),
                cls="brand-title"
            ),
            href="/",
            cls="brand-wrapper"
        ),
        Div(
            A("🎵 Library", hx_get="/library", hx_target=".main-view", cls="btn-header") if show_library_btn else None,
            cls="header-links"
        ),
        cls="app-header"
    )


@app.get("/")
def index():
    global is_initialized
    hero_btn = Button("Go to Library ➜", hx_get="/library", hx_swap="innerHTML", hx_target=".main-view", cls="btn-start") if is_initialized else Button("Start Migration ➜", hx_get="/start", hx_swap="innerHTML", hx_target=".main-view", id="start-button", cls="btn-start")
    return Title("Spotify to YouTube Music"), app_header(show_library_btn=is_initialized), Main(
        Div(
            Div(
                Span("✨ Seamless Library Migration", cls="hero-pill"),
                H1("Transfer Your Music to ", Span("YouTube Music", cls="hero-gradient-text"), cls="hero-title"),
                P("Export all your Spotify playlists, albums, and liked songs directly to YouTube Music with smart song matching.", cls="hero-desc"),
                hero_btn,
                cls="hero-card"
            ),
            Div(
                Div(
                    Div("⚡", cls="feature-icon"),
                    H3("Parallel Search", cls="feature-title"),
                    P("Multi-threaded engine finds matching songs on YouTube Music quickly.", cls="feature-desc"),
                    cls="feature-box"
                ),
                Div(
                    Div("🎯", cls="feature-icon"),
                    H3("Preview & Edit", cls="feature-title"),
                    P("Review every matched song before creation. Rematch or deselect with one click.", cls="feature-desc"),
                    cls="feature-box"
                ),
                Div(
                    Div("🔒", cls="feature-icon"),
                    H3("100% Local & Private", cls="feature-title"),
                    P("Runs securely on your computer. Credentials never leave your machine.", cls="feature-desc"),
                    cls="feature-box"
                ),
                cls="features-grid"
            )
        ),
        cls="main-container main-view"
    )


@app.get("/check_auth")
def check_auth():
    global login_statuses, is_initialized
    if is_initialized:
        return RedirectResponse("/library")
    if login_statuses["status"] is None:
        return Div(
            Div(cls="spinner"),
            H3("Launching Browser...", cls="status-title"),
            P("Opening a secure browser window. Checking your Spotify & YouTube Music login status...", cls="status-desc"),
            hx_get="/check_auth",
            hx_swap="outerHTML",
            hx_trigger="every 1s",
            cls="status-card"
        )
    elif login_statuses["type"] == "ytm":
        return Div(
            Div("🔴", style="font-size: 40px; margin-bottom: 12px;"),
            H3("Log in to YouTube Music", cls="status-title"),
            P("You are logged into Spotify, but we need you to authenticate with YouTube Music.", cls="status-desc"),
            Div(
                Ol(
                    Li("Switch to the Chrome window that just opened."),
                    Li("Open a new tab and sign in to the Google account you use for YouTube Music."),
                    Li("After logging in, switch back here and click ", Strong("Done"), " below.")
                ),
                cls="instruction-steps"
            ),
            Button("Done, I'm Logged In ➜", hx_get="/user_confirm_login", id="done-button", hx_swap="innerHTML", hx_target=".main-view", cls="btn-start"),
            cls="status-card"
        )
    elif not login_statuses["status"]:
        return Div(
            Div("🟢", style="font-size: 40px; margin-bottom: 12px;"),
            H3("Sign in to your Accounts", cls="status-title"),
            P("Please authenticate in the browser window to proceed.", cls="status-desc"),
            Div(
                Ol(
                    Li("In the Chrome window that opened, log in to your ", Strong("Spotify"), " account."),
                    Li("Open a new tab and log in to your ", Strong("Google / YouTube Music"), " account."),
                    Li("Return here and click ", Strong("Done"), " below.")
                ),
                cls="instruction-steps"
            ),
            Button("Done, I'm Logged In ➜", hx_get="/user_confirm_login", id="done-button", hx_swap="innerHTML", hx_target=".main-view", cls="btn-start"),
            cls="status-card"
        )
    else:
        return RedirectResponse("/user_confirm_login")


@app.get("/update_login")
def update_login(status: bool = None, type: str = None):
    global login_statuses
    login_statuses["status"] = status
    login_statuses["type"] = type


@app.get("/start")
def start():
    global is_starting, is_initialized
    if is_initialized:
        return RedirectResponse("/library")
    if not is_starting:
        is_starting = True
        threading.Thread(target=start_sess, daemon=True).start()
    return RedirectResponse("/check_auth")


@app.get("/check_user_confirmation")
def check_user_confirmation():
    global user_confirm_login_spot
    return {"confirmed": user_confirm_login_spot}


@app.get("/user_confirm_login")
def user_confirm_login():
    global user_confirm_login_spot
    user_confirm_login_spot = True
    return Div(
        Div(cls="spinner"),
        H3("Loading Your Spotify Library...", cls="status-title"),
        P("Fetching playlists, albums, and saved tracks. This usually takes 15-30 seconds...", cls="status-desc"),
        hx_trigger="every 1s",
        hx_get="/is_library_built",
        hx_swap="innerHTML",
        hx_target=".main-view",
        cls="status-card"
    )


@app.get("/is_library_built")
def is_library_built():
    global is_initialized
    if not is_initialized:
        return Div(
            Div(cls="spinner"),
            H3("Loading Your Spotify Library...", cls="status-title"),
            P("Fetching playlists, albums, and saved tracks. This usually takes 15-30 seconds...", cls="status-desc"),
            hx_trigger="every 1s",
            hx_get="/is_library_built",
            hx_swap="innerHTML",
            hx_target=".main-view",
            cls="status-card"
        )
    else:
        return RedirectResponse("/library")


@app.get("/library")
def library_view(req=None):
    global spot, loaded_library, is_initialized
    if spot is None or not is_initialized:
        return RedirectResponse("/")
    library = spot.library

    search_script = Script("""
    function filterLibrary() {
        const q = (document.getElementById('library-search').value || '').toLowerCase().trim();
        document.querySelectorAll('.item-card').forEach(el => {
            const title = (el.querySelector('.card-title')?.textContent || '').toLowerCase();
            el.style.display = title.includes(q) ? 'flex' : 'none';
        });
        document.querySelectorAll('.category-section').forEach(sec => {
            const cards = sec.querySelectorAll('.item-card');
            const hasVisible = Array.from(cards).some(c => c.style.display !== 'none');
            sec.style.display = hasVisible ? 'block' : 'none';
        });
    }
    """)

    has_liked = library.get('HasLikedSongs', False)
    playlists = library.get('Playlists', [])
    albums = library.get('Albums', [])
    artists = library.get('Artists', [])

    liked_card = A(
        Div(
            Div("♥", cls="liked-songs-icon"),
            Div(
                H3("Liked Songs"),
                P("All your saved Spotify favorites ready for migration"),
                cls="liked-songs-info"
            ),
            cls="liked-songs-left"
        ),
        Span("Convert Playlist ➜", cls="liked-songs-btn"),
        hx_get="/uri/liked",
        hx_target=".main-view",
        cls="liked-songs-card"
    ) if has_liked else None

    playlists_section = Div(
        Div(
            H3("Playlists", cls="category-title"),
            Span(f"{len(playlists)}", cls="category-count"),
            cls="category-header"
        ),
        Div(*[
            A(
                Div("♫", cls="card-icon icon-playlist"),
                Div(
                    P(pt['name'], cls="card-title"),
                    P("Playlist", cls="card-sub"),
                    cls="card-content"
                ),
                Span("➜", cls="card-arrow"),
                hx_get=f"/uri/{pt['uri']}?title={quote(pt['name'])}",
                hx_target=".main-view",
                cls="item-card"
            )
            for pt in playlists
        ], cls="cards-grid"),
        cls="category-section"
    ) if playlists else None

    albums_section = Div(
        Div(
            H3("Albums", cls="category-title"),
            Span(f"{len(albums)}", cls="category-count"),
            cls="category-header"
        ),
        Div(*[
            A(
                Div("💿", cls="card-icon icon-album"),
                Div(
                    P(al['name'], cls="card-title"),
                    P("Album", cls="card-sub"),
                    cls="card-content"
                ),
                Span("➜", cls="card-arrow"),
                hx_get=f"/uri/{al['uri']}?title={quote(al['name'])}",
                hx_target=".main-view",
                cls="item-card"
            )
            for al in albums
        ], cls="cards-grid"),
        cls="category-section"
    ) if albums else None

    artists_section = Div(
        Div(
            H3("Artists", cls="category-title"),
            Span(f"{len(artists)}", cls="category-count"),
            cls="category-header"
        ),
        Div(*[
            A(
                Div("🎤", cls="card-icon icon-artist"),
                Div(
                    P(at['name'], cls="card-title"),
                    P("Artist Top Tracks", cls="card-sub"),
                    cls="card-content"
                ),
                Span("➜", cls="card-arrow"),
                hx_get=f"/uri/{at['uri']}?title={quote(at['name'])}",
                hx_target=".main-view",
                cls="item-card"
            )
            for at in artists
        ], cls="cards-grid"),
        cls="category-section"
    ) if artists else None

    content = Div(
        search_script,
        Div(
            H2("Your Spotify Library", cls="library-title"),
            P("Choose any playlist, album, or liked songs to convert to YouTube Music.", cls="library-subtitle"),
            cls="library-hero"
        ),
        Div(
            Span("🔍", cls="search-icon"),
            Input(type="text", id="library-search", cls="search-input", placeholder="Filter by name...", onkeyup="filterLibrary()"),
            cls="search-wrapper"
        ),
        liked_card,
        playlists_section,
        albums_section,
        artists_section,
    )
    loaded_library = True
    if req and req.headers.get("HX-Request"):
        return content
    return Title("Spotify Library"), app_header(show_library_btn=False), Main(content, cls="main-container main-view")


@app.get("/initialized")
def initialized():
    global is_initialized
    is_initialized = True
    return {"status": "success"}


@app.get("/uri/{uri}")
def get_uri(req, uri: str, title: str = "Liked Songs"):
    global current_playlist_title, current_uri_type
    current_playlist_title = title
    if "playlist" in uri:
        current_uri_type = "playlist"
        item = LibraryItem(title, uri, "playlist")
    elif "album" in uri:
        current_uri_type = "album"
        item = LibraryItem(title, uri, "album")
    elif "artist" in uri:
        current_uri_type = "artist"
        item = LibraryItem(title, uri, "artist")
    else:
        current_uri_type = "liked"
        item = LibraryItem(title, uri, "liked")

    if req and req.headers.get("HX-Request"):
        return item
    return Title(f"{title} | Spotify to YTM"), app_header(show_library_btn=True), Main(item, cls="main-container main-view")


def fetch_song(item):
    song_title, artist_name = item
    title, artist, vid_id = song_title, artist_name, ""
    try:
        title, artist, _, vid_id = yt.search_one(f"{song_title} ,{artist_name}")
        print(f"Fetched Song: Title: {title}, Artist: {artist}")
    except Exception as e:
        print(f"Error fetching {song_title}: {e}")
    return [title, artist, bool(vid_id), vid_id]


def fetch_equivalents(uri: str):
    global spot, yt, new_playlist
    if spot is None:
        spot = SpotifyManager()
    if yt is None:
        yt = YT_Music()
    if "playlist" in uri:
        items, _ = spot.get_playlist(uri)
    elif "album" in uri:
        items, _ = spot.get_albums(uri)
    elif "artist" in uri:
        items, _ = spot.get_artists(uri)
    else:
        items, _ = spot.get_liked()
    
    new_playlist = {"title": "", "desc": "", "items": []}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        for res in executor.map(fetch_song, items):
            new_playlist['items'].append(res)


@dataclass
class LibraryItem:
    title: str
    uri: str
    uri_type: str

    def __ft__(self):
        global spot, old_playlist
        if spot is None:
            spot = SpotifyManager()
        if self.uri_type == "playlist":
            items, success = spot.get_playlist(self.uri)
        elif self.uri_type == "album":
            items, success = spot.get_albums(self.uri)
        elif self.uri_type == "artist":
            items, success = spot.get_artists(self.uri)
        else:
            items, success = spot.get_liked()

        if not success:
            return Div(
                Div("⚠️", style="font-size: 40px; margin-bottom: 12px;"),
                H3(f"Failed to fetch {self.uri_type} '{self.title}'", style="color: var(--ytm);"),
                P(f"Details: {items}", cls="status-desc"),
                Button("← Back to Library", hx_get="/library", hx_target=".main-view", cls="btn-secondary"),
                cls="status-card"
            )

        old_playlist = items
        is_liked = (self.uri_type == "liked")

        if is_liked:
            config_bar = Div(
                Div(
                    Div(
                        Span("💡 ", style="font-size: 1.1rem;"),
                        Span("All selected tracks will be saved directly into your YouTube Music Liked Songs.", style="color: var(--text-secondary); font-size: 0.9rem; font-weight: 500;"),
                        style="display: flex; align-items: center; gap: 8px;"
                    ),
                    Div(
                        Input(type="checkbox", id="create_backup_pl", name="create_backup_pl", value="true", cls="custom-checkbox"),
                        Label("Also create a backup copy in a standard playlist 'Liked Songs (Spotify)'", for_="create_backup_pl", style="display: inline; font-size: 0.82rem; color: var(--text-muted); cursor: pointer; user-select: none; margin: 0 0 0 8px;"),
                        style="display: flex; align-items: center; margin-top: 4px;"
                    ),
                    cls="config-left"
                ),
                Div(
                    Button("Fetch All YouTube Equivalents 🚀", hx_get=f"/start_fetch_equi?uri={self.uri}", hx_swap="outerHTML", cls="btn-primary-fetch", id="update-btn"),
                    cls="config-right"
                ),
                cls="action-bar-compact"
            )
        else:
            config_bar = Div(
                Div(
                    Div(
                        Label("YouTube Music Playlist Title", for_="pl-title-input", cls="label-compact"),
                        Input(type="text", id="pl-title-input", name="title", value=self.title, required=True, cls="input-compact"),
                        style="flex: 1; min-width: 200px;"
                    ),
                    Div(
                        Label("Description (Optional)", for_="pl-desc-input", cls="label-compact"),
                        Input(type="text", id="pl-desc-input", name="desc", value="", cls="input-compact"),
                        style="flex: 1.5; min-width: 250px;"
                    ),
                    cls="config-left-inputs"
                ),
                Div(
                    Button("Fetch All YouTube Equivalents 🚀", hx_get=f"/start_fetch_equi?uri={self.uri}", hx_swap="outerHTML", cls="btn-primary-fetch", id="update-btn"),
                    cls="config-right"
                ),
                cls="action-bar-compact"
            )

        layout = Div(
            Div(
                Button("← Back to Library", hx_get="/library", hx_target=".main-view", cls="btn-secondary"),
                Div(
                    H2(self.title, Span(self.uri_type.title(), cls="badge-type")),
                    P(f"{len(items)} tracks ready to convert", cls="card-sub"),
                    cls="view-title-group"
                ),
                cls="view-header"
            ),
            config_bar,
            Div(
                Table(
                    Tr(
                        Th("#", cls="col-num"),
                        Th("Spotify Title"),
                        Th("Spotify Artist"),
                        Th("YouTube Match Status")
                    ),
                    *[
                        Tr(
                            Td(str(idx + 1), cls="col-num"),
                            Td(Strong(item[0])),
                            Td(item[1], style="color: var(--text-secondary);"),
                            Td(Span("Pending search...", cls="badge-status badge-pending"))
                        )
                        for idx, item in enumerate(items)
                    ],
                    cls="custom-table",
                    id="#item-table"
                ),
                cls="table-card"
            )
        )
        return layout


@app.get("/new_table")
def new_table():
    global new_playlist, old_playlist, current_uri_type
    table = Table(
        Tr(
            Th(
                Input(type="checkbox", id="master-select-cb", checked=True, title="Select / Deselect All", onchange="toggleSelectAll(this)", cls="custom-checkbox"),
                cls="col-check"
            ),
            Th("Spotify Title"),
            Th("Spotify Artist"),
            Th("YouTube Match"),
            Th("YouTube Artist"),
            Th("Action", style="width: 48px; text-align: center;")
        ),
        *[
            Tr(
                Td(
                    Input(type="checkbox", cls="custom-checkbox", data_idx=NotStr(str(idx)), checked=new_playlist["items"][idx][2] if len(new_playlist["items"]) >= idx + 1 else False),
                    cls="col-check"
                ),
                Td(Strong(item[0])),
                Td(item[1], style="color: var(--text-secondary);"),
                Td(
                    Span(new_playlist["items"][idx][0], cls="yt-title", style="font-weight: 600; color: var(--text-primary);") if len(new_playlist["items"]) >= idx + 1 and new_playlist["items"][idx][0] else Span("Searching...", cls="badge-status badge-pending")
                ),
                Td(
                    Span(new_playlist["items"][idx][1], cls="yt-artists", style="color: var(--text-secondary);") if len(new_playlist["items"]) >= idx + 1 and new_playlist["items"][idx][1] else ""
                ),
                Td(
                    Button("↻", cls="btn-reload-icon", title="Rematch this track",
                           hx_get=f"/refetch_item?title={quote(item[0])}&artist={quote(item[1])}&filter_str={quote((new_playlist['items'][idx][0] if len(new_playlist['items']) >= idx + 1 else '') + ', ' + (new_playlist['items'][idx][1] if len(new_playlist['items']) >= idx + 1 else ''))}&idx={idx}",
                           hx_swap="outerHTML",
                           hx_target="table") if len(new_playlist["items"]) >= idx + 1 else None,
                    style="text-align: center;"
                )
            )
            for idx, item in enumerate(old_playlist)
        ],
        cls="custom-table",
        id="#item-table"
    )

    if len(new_playlist["items"]) == len(old_playlist):
        selected_ids = [idx for idx, item in enumerate(new_playlist["items"]) if item[2] == True]
        selected_count = len(selected_ids)
        is_liked = (current_uri_type == "liked")
        
        script = """
function toggleSelectAll(master) {
    const boxes = document.querySelectorAll('input[data-idx]');
    boxes.forEach(cb => cb.checked = master.checked);
    if (boxes.length > 0) boxes[0].dispatchEvent(new Event('change', { bubbles: true }));
}

document.addEventListener('change', function(e) {
    if (e.target && e.target.classList && e.target.classList.contains('custom-checkbox')) {
        const allBoxes = document.querySelectorAll('input[data-idx]');
        const checked = document.querySelectorAll('input[data-idx]:checked');
        const count = checked.length;
        const master = document.getElementById('master-select-cb');
        if (master && e.target !== master) {
            master.checked = (allBoxes.length > 0 && count === allBoxes.length);
        }
        const btn = document.getElementById('update-btn');
        if (btn) {
            const isLiked = btn.classList.contains('btn-like-all');
            if (isLiked) {
                btn.textContent = `Add ${count} Tracks to Liked Music ❤️`;
            } else {
                btn.textContent = `Create Playlist on YouTube Music (${count} tracks) 🚀`;
            }
            btn.disabled = (count === 0);
            if (count === 0) btn.classList.add('disabled'); else btn.classList.remove('disabled');
        }
        const params = new URLSearchParams();
        checked.forEach(cb => {
            const idx = cb.dataset.idx;
            if (idx !== undefined && idx !== null) params.append('selectedIds', idx);
        });
        htmx.ajax('GET', `/bg_save?${params.toString()}`, { swap: 'none', target: 'body' });
    }
});"""

        if is_liked:
            btn = Button(
                f"Add {selected_count} Tracks to Liked Music ❤️",
                id="update-btn",
                hx_swap_oob="true",
                hx_post="/like_playlist",
                hx_target=".main-view",
                hx_include="#create_backup_pl",
                cls="btn-like-all"
            )
        else:
            btn = Button(
                f"Create Playlist on YouTube Music ({selected_count} tracks) 🚀",
                id="update-btn",
                hx_swap_oob="true",
                hx_post="/make_playlist",
                hx_target=".main-view",
                hx_include="#pl-title-input, #pl-desc-input",
                cls="btn-ytm-create"
            )
        return table, btn, Script(script)
    else:
        done_count = len(new_playlist["items"])
        total_count = len(old_playlist)
        return table, Button(f"Searching... ({done_count}/{total_count})", id="update-btn", hx_swap_oob="true", disabled=True,
                             hx_get="/new_table", 
                             hx_trigger="every 0.5s",
                             hx_swap="outerHTML",
                             hx_target="table", cls="btn-primary-fetch")


@app.get("/start_fetch_equi")
def start_fetch_equi(uri: str):
    threading.Thread(target=fetch_equivalents, daemon=True, kwargs={'uri': uri}).start()
    return Button("Searching YouTube Music...",
                  hx_get="/new_table", 
                  hx_trigger="every 1.5s",
                  hx_swap="outerHTML",
                  hx_target="table",
                  id="update-btn",
                  cls="btn-primary-fetch",
                  disabled=True)


@app.get("/refetch_item")
def refetch_item(title: str, artist: str, filter_str: str, idx: int):
    global yt, new_playlist
    new_title, new_artist, _, video_id = yt.search_one_except(f"{title} {artist}", filter_str)
    new_playlist['items'][idx][0] = new_title
    new_playlist['items'][idx][1] = new_artist
    new_playlist['items'][idx][-1] = video_id
    return RedirectResponse("/new_table")


@app.get('/bg_save')
def bg_save_selection(req):
    global new_playlist
    selected_ids = req.query_params.multi_items()
    selected_ids = [int(value) for key, value in selected_ids if key == 'selectedIds']
    for idx, _ in enumerate(new_playlist["items"]):
        if idx not in selected_ids:
            new_playlist["items"][idx][2] = False
        else:
            new_playlist["items"][idx][2] = True


@app.get('/save_selection')
def save_selection(req):
    global new_playlist, current_uri_type, current_playlist_title
    selected_ids = req.query_params.multi_items()
    selected_ids = [int(value) for key, value in selected_ids if key == 'selectedIds']
    for idx, _ in enumerate(new_playlist["items"]):
        if idx not in selected_ids:
            new_playlist["items"][idx][2] = False
        else:
            new_playlist["items"][idx][2] = True

    selected_count = sum(1 for item in new_playlist["items"] if item[2] == True)

    if current_uri_type == "liked":
        form = Form(
            H3("❤️ Add to 'Liked Music'", style="margin-top:0; font-weight: 700; color: #ff0055;"),
            P(f"The {selected_count} selected tracks will be liked directly on YouTube Music, appearing officially in your 'Liked Music' library!", cls="card-sub", style="margin-bottom: 20px; line-height: 1.5;"),
            Div(
                Input(type="checkbox", id="create_backup_pl", name="create_backup_pl", value="true", cls="custom-checkbox", style="margin-right: 12px;"),
                Label("Also create a standard playlist 'Liked Songs (Spotify)' as a backup copy", for_="create_backup_pl", style="display: inline; font-size: 0.95rem; color: var(--text-secondary); cursor: pointer; user-select: none;"),
                style="display: flex; align-items: center; margin-bottom: 24px; background: rgba(255,255,255,0.03); padding: 14px 18px; border-radius: 10px; border: 1px solid var(--border-color);"
            ),
            Button(f"Add {selected_count} Tracks to Liked Music ❤️", cls="btn-like-all", style="width: 100%; justify-content: center;"),
            action="/like_playlist",
            method="post",
            hx_post="/like_playlist",
            hx_target=".main-view",
            cls="save-form-card"
        )
        return form

    form = Form(
        H3("Create YouTube Music Playlist", style="margin-top:0; font-weight: 700;"),
        P(f"Ready to import {selected_count} selected tracks.", cls="card-sub", style="margin-bottom: 20px;"),
        Label('Playlist Title'),
        Input(type="text", name="title", value=current_playlist_title or "My Converted Playlist", required=True),
        Label('Description (Optional)'),
        Input(type="textarea", name="desc", placeholder="Converted from Spotify using Spotify to YTM"),
        Button(f"Create Playlist on YouTube Music ({selected_count} tracks) 🚀", cls="btn-ytm-create", style="width: 100%; justify-content: center; margin-top: 10px;"),
        action="/make_playlist",
        method="post",
        hx_post="/make_playlist",
        hx_target=".main-view",
        cls="save-form-card"
    )

    return form


def process_likes_thread(vid_ids, create_backup):
    global like_task, yt
    if yt is None:
        yt = YT_Music()

    if create_backup:
        try:
            yt.create_and_add("Liked Songs (Spotify)", "Backup of Spotify Liked Songs", vid_ids)
        except Exception as e:
            print("Backup playlist creation error:", e)

    # In YouTube Music, the newest liked song appears at the top.
    # To preserve Spotify's chronological order, like them in reverse (oldest -> newest):
    ordered_ids = vid_ids[::-1]

    def on_progress(done_count, total_count):
        like_task["done"] = done_count

    try:
        yt.rate_songs(ordered_ids, rating="LIKE", progress_callback=on_progress, delay=0.35)
    except Exception as e:
        like_task["error"] = str(e)
    finally:
        like_task["completed"] = True


@app.post('/like_playlist')
def like_playlist(create_backup_pl: str = "false"):
    global new_playlist, like_task
    create_backup = (create_backup_pl == "true")
    vid_ids = [item[-1] for item in new_playlist["items"] if item[2] == True and item[-1]]
    total = len(vid_ids)

    like_task = {
        "active": True,
        "done": 0,
        "total": total,
        "completed": False if total > 0 else True,
        "error": None,
        "backup_created": create_backup
    }

    if total > 0:
        threading.Thread(target=process_likes_thread, args=(vid_ids, create_backup), daemon=True).start()

    return Div(
        Div(cls="spinner"),
        H3("Adding to 'Liked Music'...", cls="status-title", style="color: #ff0055;"),
        P(f"Adding tracks to your YouTube Music Liked Songs (0 / {total})...", cls="status-desc", id="like-progress-text"),
        Div(
            Div(cls="progress-bar-fill", style="width: 0%;"),
            cls="progress-bar-container"
        ),
        hx_get="/like_progress",
        hx_trigger="every 0.5s",
        hx_target="this",
        hx_swap="outerHTML",
        cls="progress-card"
    )


@app.get("/like_progress")
def like_progress():
    global like_task
    done = like_task["done"]
    total = like_task["total"]
    pct = int((done / total) * 100) if total > 0 else 100

    if not like_task["completed"]:
        return Div(
            Div(cls="spinner"),
            H3("Adding to 'Liked Music'...", cls="status-title", style="color: #ff0055;"),
            P(f"Liking tracks ({done} / {total}) • {pct}% completed...", cls="status-desc", id="like-progress-text"),
            Div(
                Div(cls="progress-bar-fill", style=f"width: {pct}%;"),
                cls="progress-bar-container"
            ),
            hx_get="/like_progress",
            hx_trigger="every 0.5s",
            hx_target="this",
            hx_swap="outerHTML",
            cls="progress-card"
        )
    else:
        backup_msg = " (and a backup playlist 'Liked Songs (Spotify)' was also created!)" if like_task.get("backup_created") else ""
        return Div(
            Div("❤️", style="font-size: 56px; margin-bottom: 16px;"),
            H2("All Tracks Added to Liked Music!", style="color: #ff0055; margin-bottom: 8px; font-weight: 800;"),
            P(f"All {done} tracks are now in your official <strong>Liked Music</strong> section on YouTube Music{backup_msg}.", cls="status-desc"),
            P("You can open YouTube Music and start listening right away! Returning to library in 5 seconds...", style="color: var(--text-muted); font-size: 0.9rem;"),
            Button("Return to Library Now ➜", hx_get="/library", hx_target=".main-view", cls="btn-secondary", style="margin-top: 16px;"),
            Script("setTimeout(() => {window.location.href = '/library';}, 5000)"),
            cls="success-card",
            style="border-color: rgba(255, 0, 85, 0.4);"
        )


@app.post('/make_playlist')
def make_playlist(title: str = "", desc: str = ""):
    global new_playlist, yt, current_playlist_title
    if not title:
        title = current_playlist_title or "My Converted Playlist"
    if yt is None:
        yt = YT_Music()
    vid_ids = [item[-1] for item in new_playlist["items"] if item[2] == True and item[-1]]
    try:
        success = yt.create_and_add(title, desc, vid_ids)
    except Exception as e:
        print("Exception in make_playlist:", e)
        success = False
    if success:
        return Div(
            Div("🎉", cls="success-icon"),
            H2("Playlist Created Successfully!", style="color: var(--spotify); margin-bottom: 8px; font-weight: 800;"),
            P(f"Successfully transferred {len(vid_ids)} tracks into '{title}' on YouTube Music.", cls="status-desc"),
            P("You can now open YouTube Music and listen right away! Returning to library in 5 seconds...", style="color: var(--text-muted); font-size: 0.9rem;"),
            Button("Return to Library Now ➜", hx_get="/library", hx_target=".main-view", cls="btn-secondary", style="margin-top: 16px;"),
            Script("setTimeout(() => {window.location.href = '/library';}, 5000)"),
            cls="success-card"
        )
    else:
        return Div(
            Div("⚠️", style="font-size: 48px; margin-bottom: 12px;"),
            H3("Error Creating Playlist", style="color: var(--ytm);"),
            P("An error occurred while communicating with YouTube Music. Please check your credentials.", cls="status-desc"),
            Button("Back to Library", hx_get="/library", hx_target=".main-view", cls="btn-secondary"),
            cls="status-card"
        )


if __name__ == '__main__':
    serve()