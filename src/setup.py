import os
import re
import json
import shutil
import subprocess
import requests
import urllib
import time
import undetected_chromedriver as uc
from os import path
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

_CHROMIUM_NAMES = [
    "brave-browser", "brave",
    "chromium", "chromium-browser",
    "google-chrome", "google-chrome-stable",
    "microsoft-edge", "microsoft-edge-stable",
    "vivaldi", "vivaldi-stable",
    "opera",
]

_CHROMIUM_PATHS = [
    "/usr/bin/brave-browser",
    "/opt/brave.com/brave/brave",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/snap/bin/chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/microsoft-edge",
    "/usr/bin/vivaldi",
    "/usr/bin/opera",
]


def _is_exec(p):
    return bool(p) and os.path.isfile(p) and os.access(p, os.X_OK)


def find_chromium_browser():
    """Devuelve la ruta de un navegador basado en Chromium instalado."""
    env_path = os.environ.get("CHROME_BIN")
    if _is_exec(env_path):
        return env_path
    for name in _CHROMIUM_NAMES:
        p = shutil.which(name)
        if _is_exec(p):
            return p
    for p in _CHROMIUM_PATHS:
        if _is_exec(p):
            return p
    return None


def _chromium_major(browser_path):
    """Devuelve la versión mayor del navegador (p. ej. 155), o None si no se puede leer."""
    try:
        out = subprocess.run([browser_path, "--version"], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"(\d+)\.", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


class SetupManager:

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._webdriver_running = False
        return cls._instance
    
    def __init__(self):
        if not self._webdriver_running:
            pwd = path.dirname(__file__)
            browser_path = find_chromium_browser()
            major = _chromium_major(browser_path) if browser_path else None
            print(f"[INFO] Usando navegador: {browser_path or 'predeterminado de undetected-chromedriver'}")

            options = uc.ChromeOptions()
            if browser_path:
                options.binary_location = browser_path
            options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})  # this took way too long

            self.driver = uc.Chrome(
                options=options,
                user_data_dir=f"{pwd}{path.sep}webdriver_profile2",
                version_main=major,
            )
            self._webdriver_running = True

            self.spotify_cookies = None
            self._login_spotify()
            self.library = {
                'Albums' : [],
                'Artists' : [],
                'Folders' : [],
                'HasLikedSongs' : False,
                'Playlists' : [],
                'TrashItems' : 0
            }

            self.has_p_keys = False

            self.persisted_qs = {
                'Albums' : '',
                'Artists' : '',
                'LikedSongs' : '',
                'Playlists' : '',
            }
            self.yt_cookies = None

        if not self.yt_cookies:
            self._get_ytm_cookies()

    def __exit__(self):
        if self._webdriver_running:
            self.driver.quit()
            self._webdriver_running = False
        return self

    def _login_spotify(self):
        # opening the homepage
        self.driver.get('https://open.spotify.com')
        
        #checking if alraedy logged in
        logged_in = True
        try:
            # we wait for the login button
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '[data-testid="login-button"]'))
            )
            logged_in = False
        except TimeoutException:
            logged_in = True
        if not logged_in:
            user_confirm = False
            requests.get("http://localhost:5001/update_login?status=false&type=spotify")
            while not user_confirm:
                time.sleep(1)
                res = requests.get("http://localhost:5001/check_user_confirmation")
                user_confirm = "true" in res.text
        # capture spotify session cookies for use in direct API calls
        self.spotify_cookies = self._extract_cookie_header()
        return logged_in
    
    def _extract_cookie_header(self):
        """Build a cookie header string from the current browser session."""
        cookies = self.driver.get_cookies()
        return "; ".join(f"{c['name']}={c['value']}" for c in cookies)

    @staticmethod
    def _extract_auth(url,headers):
        try:
            auth = headers['authorization']
            c_token = headers['client-token']
            temp_url = urllib.parse.unquote_plus(url)
            url_j = json.loads('{"id": ' + temp_url.split('&variables=')[1].replace('&extensions=', ',"extensions":') + '}')
            persisted =  json.dumps(url_j['extensions'])
            return c_token, auth, persisted
        except KeyError:
            temp_url = urllib.parse.unquote_plus(url)
            url_j = json.loads('{"id": ' + temp_url.split('&variables=')[1].replace('&extensions=', ',"extensions":') + '}')
            persisted =  json.dumps(url_j['extensions'])
            return None, None, json.dumps(url_j['extensions'])

    @staticmethod
    def _extract_auth_from_body(body, headers):
        try:
            body_json = json.loads(body)
            auth = headers['authorization']
            c_token = headers['client-token']
            persisted_query = json.dumps(body_json['extensions'])
            return c_token, auth, persisted_query
        except KeyError:
            raise KeyError("Could not extract authorization or client token from the request body.")
        

    def _extract_auth_from_network_logs(self, operation_name):
        logs = self.driver.get_log("performance")
        for log in logs:
            message = json.loads(log["message"])["message"]
            if message["method"] == "Network.requestWillBeSent":
                request = message["params"]["request"]
                url = request["url"]
                body = request.get("postData", "")
                if f"operationName={operation_name}" in url:
                    headers = request["headers"]
                    client_token, authorization, persisted_query = self._extract_auth(url,headers)
                    if client_token and authorization and persisted_query:
                        return client_token, authorization, persisted_query, headers
                if f'"operationName":"{operation_name}"' in body:
                    headers = request["headers"]
                    client_token, authorization, persisted_query = self._extract_auth_from_body(body, headers)
                    if client_token and authorization and persisted_query:
                        return client_token, authorization, persisted_query, headers
        print(f"Could not find the {operation_name} request in the network logs.")
        if operation_name == "libraryV3":
            raise Exception("Could not fetch the library data. "\
                            "Make sure you are logged in to Spotify"\
                            "and the language is set to English.")
            
        return None

    
    def _get_library_auth(self):
        # turning on network logs
        self.driver.execute_cdp_cmd("Network.enable", {})
        # we go back to homepage
        self.driver.get('https://open.spotify.com')
        
        # trigger the library request
        try:
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '[aria-label="Open Your Library"]'))
            )
            library_button = self.driver.find_element(By.CSS_SELECTOR,'[aria-label="Open Your Library"]')
            library_button.click()
        except (TimeoutException, NoSuchElementException):
            try:
                collapse_button = self.driver.find_element(By.CSS_SELECTOR, '[aria-label="Collapse Your Library"]')
                collapse_button.click()
                library_button = self.driver.find_element(By.CSS_SELECTOR,'[aria-label="Open Your Library"]')
                library_button.click()
            except NoSuchElementException:
                print("Could not find the library button. Possible reasons:\n" \
                      "1. You are not logged in to Spotify.\n" \
                      "2. Your spotify is using a language other than English.")
                print("Trying to extract the library data from network logs "\
                      "without clicking the library button...")
        result = self._extract_auth_from_network_logs('libraryV3')
        if result:
            client_token, authorization, persisted_query, full_headers = result
            self.spotify_request_headers = full_headers
            return client_token, authorization, persisted_query
        raise Exception("Could not extract library auth from network logs.")


    def get_library(self):
        client_token, authorization, persisted_query = self._get_library_auth()

        url = 'https://api-partner.spotify.com/pathfinder/v1/query'
        limit = 50
        params = {
            'operationName': 'libraryV3',
            'variables': f'{{"filters":[],"order":null,"textFilter":"","features":["LIKED_SONGS","YOUR_EPISODES"],"limit":{limit},"offset":0,"flatten":false,"expandedFolders":[],"folderUri":null,"includeFoldersWhenFlattening":true}}',
            'extensions': persisted_query
        }

        # Use the exact headers the browser sent (includes Origin, Referer, app-platform, etc.)
        base_headers = getattr(self, 'spotify_request_headers', {})
        headers = {**base_headers,
            'accept': 'application/json',
            'authorization': authorization,
            'client-token': client_token,
            'content-type': 'application/json;charset=UTF-8',
            'cookie': self.spotify_cookies or '',
        }

        response = requests.get(url, headers=headers, params=params)
        print('' if response.status_code == 200 else f"Error! Code: {response.status_code}")

        if response.status_code == 403:
            # Token expired or rejected - re-extract fresh tokens and retry once
            print("Got 403, re-extracting auth tokens and retrying...")
            client_token, authorization, persisted_query = self._get_library_auth()
            headers['authorization'] = authorization
            headers['client-token'] = client_token
            params['extensions'] = persisted_query
            response = requests.get(url, headers=headers, params=params)
            print('' if response.status_code == 200 else f"Retry also failed! Code: {response.status_code}")
            if response.status_code != 200:
                print("Could not fetch library. Returning empty library.")
                return client_token, authorization, self.spotify_cookies

        if response.status_code == 200:
            res_j = json.loads(response.text)
            total_count = res_j['data']['me']['libraryV3']['totalCount']
            if total_count > limit:
                params = {
                    'operationName': 'libraryV3',
                    'variables': f'{{"filters":[],"order":null,"textFilter":"","features":["LIKED_SONGS","YOUR_EPISODES"],"limit":{(2 + total_count//25)*25},"offset":0,"flatten":false,"expandedFolders":[],"folderUri":null,"includeFoldersWhenFlattening":true}}',
                    'extensions': persisted_query
                }
                response = requests.get(url, headers=headers, params=params)
                res_j = json.loads(response.text)
            
            for cnt, item in enumerate(res_j['data']['me']['libraryV3']['items']):
                data = item['item']['data']
                try:
                    if data['__typename'] == 'PseudoPlaylist':
                        self.library['HasLikedSongs'] = True
                        continue

                    if data['__typename'] == 'NotFound':
                        self.library['TrashItems'] += 1
                        continue
                    
                    if data['__typename'] == 'Folder':
                        self.library['Folders'].append({
                            'name' : data['name'],
                            'uri' :  data['uri'],
                        })
                        continue

                    if data['__typename'] == 'Artist':
                        self.library['Artists'].append({
                            'name' : data['profile']['name'],
                            'uri' :  data['uri'],
                            # TODO: 'thumb'
                        })
                        continue
                    
                    if data['__typename'] == 'Album':
                        self.library['Albums'].append({
                            'name' : data['name'],
                            'uri' :  data['uri'],
                            # TODO: 'thumb'
                        })
                        continue 

                    if data['__typename'] == 'Playlist':
                        self.library['Playlists'].append({
                            'name' : data['name'],
                            'uri' :  data['uri'],
                            # TODO: 'thumb'
                        })
                        continue
                except KeyError:
                    raise KeyError(f"KeyError: {data['__typename']}\nMore info: {item}")
                print(f"Unsuported type: {data['__typename']}\nMore info: {item}")

        return client_token, authorization, self.spotify_cookies

    def _navigate_no_cache(self, url, wait_css='[data-testid="play-button"], [data-testid="search-input"], main', timeout=5):
        """Navigate to url with cache disabled so network requests appear in perf logs."""
        self.driver.execute_cdp_cmd('Network.enable', {})
        self.driver.execute_cdp_cmd('Network.setCacheDisabled', {'cacheDisabled': True})
        self.driver.get(url)
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, wait_css))
            )
        except TimeoutException:
            pass  # page might still have sent the network request
        self.driver.execute_cdp_cmd('Network.setCacheDisabled', {'cacheDisabled': False})

    def _get_persisted_liked(self):
        self._navigate_no_cache('https://open.spotify.com/collection/tracks')
        result = self._extract_auth_from_network_logs('fetchLibraryTracks')
        if result:
            client_token, authorization, persisted_query, _ = result
            self.persisted_qs['LikedSongs'] = persisted_query
            return True
        self.persisted_qs['LikedSongs'] = json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "087278b20b743578a6262c2b0b4bcd20d879c503cc359a2285baf083ef944240"}})
        return True

    def _get_persisted_playlists(self):
        # Use user's own playlist from library if available, otherwise generic search
        url = f"https://open.spotify.com/playlist/{self.library['Playlists'][0]['uri'].split(':')[-1]}" if self.library.get('Playlists') else 'https://open.spotify.com/search/a'
        self._navigate_no_cache(url)
        result = (self._extract_auth_from_network_logs('fetchPlaylist') or
                  self._extract_auth_from_network_logs('fetchPlaylistWithGatedEntityRelations'))
        if result:
            client_token, authorization, persisted_query, _ = result
            self.persisted_qs['Playlists'] = persisted_query
            return True
        self.persisted_qs['Playlists'] = json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "21ea11a6ac75a5f3e01fd365d29c18e0a4a8b7dc09f89bbb5d73910190c6acaf"}})
        return True

    def _get_persisted_albums(self):
        # Use user's own album from library if available, otherwise generic search
        url = f"https://open.spotify.com/album/{self.library['Albums'][0]['uri'].split(':')[-1]}" if self.library.get('Albums') else 'https://open.spotify.com/search/a'
        self._navigate_no_cache(url)
        result = self._extract_auth_from_network_logs('getAlbum')
        if result:
            client_token, authorization, persisted_query, _ = result
            self.persisted_qs['Albums'] = persisted_query
            return True
        self.persisted_qs['Albums'] = json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "0b6ce3511e1b02e4a40fa95440f992acbe85080eb308af9194322d708fc1914f"}})
        return True

    def _get_persisted_artists(self):
        # Use user's own artist from library if available, otherwise generic search
        url = f"https://open.spotify.com/artist/{self.library['Artists'][0]['uri'].split(':')[-1]}" if self.library.get('Artists') else 'https://open.spotify.com/search/a'
        self._navigate_no_cache(url)
        result = self._extract_auth_from_network_logs('queryArtistOverview')
        if result:
            client_token, authorization, persisted_query, _ = result
            self.persisted_qs['Artists'] = persisted_query
            return True
        self.persisted_qs['Artists'] = json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "9f8134ef565e78621f1e1793555bd6633c5ac144ae0f89604ed3ae3f80b3c8e6"}})
        return True

    def get_persist_queries(self):
        if not self.has_p_keys:
            if self.library['Albums']:
                self._get_persisted_albums()
            if self.library['Artists']:
                self._get_persisted_artists()
            if self.library['Playlists']:
                self._get_persisted_playlists()
            if self.library['HasLikedSongs']:
                self._get_persisted_liked()
            self.has_p_keys = True

    def _login_ytm(self):
        self.driver.get("https://music.youtube.com/")
         
        # check if already logged in:
        logged_in = False
        try:
            WebDriverWait(self.driver,5).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '.settings-button'))
            )
            logged_in = True
        except TimeoutException:
            try:
                self.driver.find_element(By.CSS_SELECTOR, '.sign-in-link')
            except:
                raise Exception("Network Error")
        if not logged_in:
            user_confirm = False
            requests.get("http://localhost:5001/update_login?status=false&type=ytm")
            while not user_confirm:
                time.sleep(1)
                res = requests.get("http://localhost:5001/check_user_confirmation")
                user_confirm = "true" in res.text
        requests.get("http://localhost:5001/update_login?status=true")
        return logged_in
    
    def _get_cookies(self):
        return self.driver.get_cookies()

    def _get_ytm_cookies(self):
        self._login_ytm()
        # turning on network logs again just to be sure
        self.driver.execute_cdp_cmd("Network.enable", {})
        # the driver might be already on the home page but going back to ytm just in case
        self.driver.get('https://music.youtube.com/')

        WebDriverWait(self.driver,5).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '.settings-button'))
        )

        last_height = self.driver.execute_script("return document.body.scrollHeight")

        while True:
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight*0.90);")

            time.sleep(0.5)

            new_height = self.driver.execute_script("return document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height

        logs = self.driver.get_log("performance")

        for log in logs:
            message = json.loads(log["message"])["message"]
            if message["method"] == "Network.requestWillBeSent":
                request = message["params"]["request"]
                url = request["url"]
                # `browse?` is what we need for the cookies
                if "browse?" in url:
                    self.yt_cookies = request["headers"]
                    cookies_j = self._get_cookies()
                    extracted_c = ""
                    for cookie in cookies_j:
                        c = f"{cookie['name']}={cookie['value']}; "
                        extracted_c += c
                    self.yt_cookies['cookie'] = extracted_c[:-2]
                    return True
