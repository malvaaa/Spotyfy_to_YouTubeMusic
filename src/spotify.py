import requests
import json 
import os 
import time
from src.setup import SetupManager

FALLBACK_HASHES = {
    'Playlists': json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "21ea11a6ac75a5f3e01fd365d29c18e0a4a8b7dc09f89bbb5d73910190c6acaf"}}),
    'Albums': json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "0b6ce3511e1b02e4a40fa95440f992acbe85080eb308af9194322d708fc1914f"}}),
    'Artists': json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "9f8134ef565e78621f1e1793555bd6633c5ac144ae0f89604ed3ae3f80b3c8e6"}}),
    'LikedSongs': json.dumps({"persistedQuery": {"version": 1, "sha256Hash": "087278b20b743578a6262c2b0b4bcd20d879c503cc359a2285baf083ef944240"}}),
}

class SpotifyManager:
    def __init__(self):
        if os.path.exists('spotify_auth.json'):
            with open('spotify_auth.json', 'r') as f:
                saved_data = json.load(f)
            if time.time() > saved_data['expires']:
                os.remove('spotify_auth.json')
            else:
                self.authorization = saved_data['authorization']
                self.client_token = saved_data['client_token']
                self.persisted_queries = saved_data['persisted_queries']
                for key, fallback in FALLBACK_HASHES.items():
                    if not self.persisted_queries.get(key):
                        self.persisted_queries[key] = fallback
                self.library = saved_data['library']
                self.spotify_cookies = saved_data.get('spotify_cookies', '')
                self.session = None

        if not os.path.exists('spotify_auth.json'):
            self.session = SetupManager()
            self.client_token, self.authorization, self.spotify_cookies = self.session.get_library()
            self.library = self.session.library
            if not self.session.has_p_keys:
                self.session.get_persist_queries()
            self.persisted_queries = self.session.persisted_qs
            for key, fallback in FALLBACK_HASHES.items():
                if not self.persisted_queries.get(key):
                    self.persisted_queries[key] = fallback
            with open('spotify_auth.json', 'w') as f:
                json.dump({
                   'client_token'       :   self.client_token,
                   'authorization'      :   self.authorization,
                   'library'            :   self.library,
                   'persisted_queries'  :   self.persisted_queries,
                   'spotify_cookies'    :   self.spotify_cookies,
                   'expires'            :   time.time() + 60*60 # looks like the tokens expire in 1 hour
                },f)
        
        if getattr(self, 'session', None) is not None:
            try:
                requests.get("http://127.0.0.1:5001/initialized", timeout=1.0)
            except Exception:
                pass

    def _get_res_from_spot(self, operation, persisted, uri=None,limit=50):
        variables = {
            "uri" : uri if uri else "",
            "locale":"",
            "offset":0,
            "limit":limit,
            "enableWatchFeedEntrypoint":False if operation == "fetchPlaylist" else "",
        }
        if variables['uri'] == "":
            del variables['uri']
        endpoint = 'https://api-partner.spotify.com/pathfinder/v1/query'
        params = {
            'operationName': f'{operation}',
            'variables': json.dumps(variables),
            'extensions': persisted
        }
        headers = {
            'accept': 'application/json',
            'authorization': self.authorization,
            'client-token': self.client_token,
            'content-type': 'application/json;charset=UTF-8',
            'app-platform': 'WebPlayer',
            'origin': 'https://open.spotify.com',
            'referer': 'https://open.spotify.com/',
            'spotify-app-version': '1.2.55.586.g5c5b5e8f',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
        }
        if getattr(self, 'spotify_cookies', None):
            headers['cookie'] = self.spotify_cookies
        response = requests.get(endpoint, headers=headers, params=params)
        if response.status_code == 200:
            res_j = json.loads(response.text)
            return res_j, True
        return response.status_code, False
    
    @staticmethod
    def _extract_from_trackv2(tracks):
        extracted = []
        for track in tracks:
            track = track['track'] if 'track' in track else track['data']
            if 'name' not in track or track['name'].strip() == '': continue
            artists = "".join([","+artist['profile']['name'] for artist in track['artists']['items']]) if 'artists' in track else ""
            extracted.append((track['name'],artists[1:]))
        return extracted

    def get_playlist(self,uri,limit=50):
        persisted = self.persisted_queries.get('Playlists') or FALLBACK_HASHES['Playlists']
        res_j, success = self._get_res_from_spot('fetchPlaylist', persisted, uri, limit)
        if success:
            tracks = res_j['data']['playlistV2']['content']
            total_count = int(tracks['totalCount'])
            if total_count > limit:
                return self.get_playlist(uri,total_count + 50 - (total_count % 50))
            fixed_tracks = [track['itemV2'] for track in tracks['items']]
            extracted = self._extract_from_trackv2(fixed_tracks)
            return extracted, success
        return res_j, success
    
    def get_artists(self,uri):
        # currently only choosing the topTracks
        persisted = self.persisted_queries.get('Artists') or FALLBACK_HASHES['Artists']
        res_j, success = self._get_res_from_spot('queryArtistOverview', persisted, uri)
        if success:
            top_tracks = res_j['data']['artistUnion']['discography']['topTracks']
            extracted = self._extract_from_trackv2(top_tracks['items'])
            return extracted, success
        return res_j, success

    def get_albums(self,uri,limit=50):
        persisted = self.persisted_queries.get('Albums') or FALLBACK_HASHES['Albums']
        res_j, success = self._get_res_from_spot('getAlbum', persisted, uri, limit)
        if success:
            tracks = res_j['data']['albumUnion']['tracksV2']
            total_count = int(tracks['totalCount'])
            if total_count > limit:
                return self.get_albums(uri,total_count + 50 - (total_count % 50))
            extracted = self._extract_from_trackv2(tracks['items'])
            return extracted, success
        return res_j, success
    
    def get_liked(self,limit=50):
        persisted = self.persisted_queries.get('LikedSongs') or FALLBACK_HASHES['LikedSongs']
        res_j, success =  self._get_res_from_spot('fetchLibraryTracks', persisted, limit=limit)
        if success:
            tracks = res_j['data']['me']['library']['tracks']
            total_count = int(tracks['totalCount'])
            if total_count > limit:
                return self.get_liked(total_count + 50 - (total_count % 50))
            fixed_tracks = [track['track'] for track in tracks['items']]
            extracted = self._extract_from_trackv2(fixed_tracks)
            return extracted, success
        return res_j, success
