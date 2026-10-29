import os
import json 
import time
import requests
import ytmusicapi
import concurrent.futures
from thefuzz import process, fuzz
from src.setup import SetupManager

class YT_Music:
    def __init__(self):
        if not os.path.exists('yt_headers.json'):
            self.session = SetupManager()
            self.cookies = self.session.yt_cookies
            with open('yt_headers.json', 'w') as f:
                json.dump(self.cookies,f)

        try:
            self.yt_sess = ytmusicapi.YTMusic("yt_headers.json")
        except Exception as e:
            print(e)
        if getattr(self, 'session', None) is not None:
            try:
                requests.get("http://127.0.0.1:5001/update_login?status=true", timeout=0.2)
            except Exception:
                pass
        self.filter_list = {}

    def search_one(self,q,search_from_limit=25,filter='songs'):
        search_results = self.yt_sess.search(q,limit=search_from_limit,filter=filter if filter != '' else None)
        # only search from the `topResult`, 2nd and third result
        search_dict = {}
        search_arr = []
        for result in search_results:
            res_type = result['resultType']
            if  res_type == "video" or res_type == "song":
                searchable_text = result['title'] + ", " + ", ".join([artist['name'] for artist in result['artists']])
                search_dict[searchable_text] = (result['videoId'], result['artists'], result['title'])
                search_arr.append(searchable_text)
                if (len(search_arr)) >= 3: break
        if len(search_arr) == 0:
            # this is probably because the query is too long
            # so we remove the last artist in the query and try again
            if len(q.split(',')) > 1:
                q = q.split(',')
                q = ", ".join(q[:-1])
                return self.search_one(q,search_from_limit,filter=filter)
            else:
                return self.search_one(q,search_from_limit,filter='')
        choice, confidence = process.extractOne(q, search_arr)
        if confidence < 85 and filter != '':
            return self.search_one(q,search_from_limit,filter='')
        # including artists aswell now
        return (search_dict[choice][2],", ".join([artist['name'] for artist in search_dict[choice][1]]),confidence,search_dict[choice][0])

    def search_one_except(self,q,filter_str, search_from_limit=25,retries=0,filter='songs'):
        search_results = self.yt_sess.search(q,limit=search_from_limit,filter=filter if filter != '' else None)
        # remove the result that contains `filter_str`
        # only search from the `topResult`, 2nd and third result
        if not q in self.filter_list:
            self.filter_list[q] = {filter_str,}
        else:
            self.filter_list[q].add(filter_str)
        search_dict = {}
        search_arr = []
        for result in search_results:
            res_type = result['resultType']
            if  res_type == "video" or res_type == "song":
                current_str = result['title'] + ", " + ", ".join([artist['name'] for artist in result['artists']])
                if current_str in self.filter_list[q]:
                    continue
                searchable_text = result['title'] + ", " + ", ".join([artist['name'] for artist in result['artists']])
                search_dict[searchable_text] = (result['videoId'], result['artists'], result['title'])
                search_arr.append(searchable_text)
                if (len(search_arr)) >= 3: break
        if len(search_arr) == 0:
            if retries > 2:
                self.filter_list[q] = set()
            return self.search_one_except(q,filter_str,search_from_limit+25,retries+1)
        choice, confidence = process.extractOne(q, search_arr)
        if confidence < 85 and filter != '':
            return self.search_one_except(q,filter_str, search_from_limit,filter='')
        # including artists aswell now
        return (search_dict[choice][2],", ".join([artist['name'] for artist in search_dict[choice][1]]),confidence,search_dict[choice][0])

    def search(self,q,limit=5,search_from_limit=25):
        search_results = self.yt_sess.search(q,limit=search_from_limit,ignore_spelling=True)
        search_dict = {}
        search_arr = []
        for result in search_results:
            cat = result['category']
            if  cat == "Top result" or cat == "Songs" or cat == "Videos":
                search_dict[result['title']] = result['videoId']
                search_arr.append(result['title'])
        choices = process.extract(q,search_arr,limit=limit,scorer=fuzz.token_sort_ratio)
        choices = [tuple(list(choice) + [search_dict[choice[0]]]) for choice in choices]
        return choices
        
    def add_multiple_to_playlist(self, playlist_id, songs):
        if not playlist_id or not songs:
            return True
        if isinstance(songs[-1], tuple):
            songs = [song[-1] for song in songs]
        # Filter out empty or invalid video IDs
        songs = [str(s).strip() for s in songs if s and str(s).strip()]
        if not songs:
            return True

        # Chunk into batches of 50 to avoid request size limits on large playlists
        chunk_size = 50
        for i in range(0, len(songs), chunk_size):
            chunk = songs[i:i+chunk_size]
            success = False
            for attempt in range(3):
                try:
                    status = self.yt_sess.add_playlist_items(playlist_id, chunk)
                    if isinstance(status, dict) and status.get('status') == 'STATUS_FAILED':
                        status = self.yt_sess.add_playlist_items(playlist_id, chunk, duplicates=True)
                    success = True
                    break
                except Exception as e:
                    print(f"Warning: error adding chunk {i//chunk_size + 1} (attempt {attempt+1}/3): {e}")
                    time.sleep(1.0 + attempt * 0.5)
            if not success:
                print(f"Failed to add chunk {i//chunk_size + 1} after 3 attempts.")
            time.sleep(0.4)
        return True
    
    def create_playlist(self, name, desc):
        try:
            pl_id = self.yt_sess.create_playlist(name, desc)
            if pl_id:
                return pl_id
        except Exception as e:
            print("Error creating playlist:", e)
        return None

    def create_and_add(self, playlist_name, desc, songs):
        try:
            playlist_id = self.create_playlist(playlist_name, desc)
            if not playlist_id:
                return False
            return self.add_multiple_to_playlist(playlist_id, songs)
        except Exception as e:
            print("Error in create_and_add:", e)
            return False

    def rate_songs(self, video_ids, rating="LIKE", progress_callback=None, delay=0.35):
        if not video_ids:
            return 0
        success_count = 0
        total = len(video_ids)
        for i, vid_id in enumerate(video_ids):
            if not vid_id:
                continue
            try:
                self.yt_sess.rate_song(vid_id, rating)
                success_count += 1
            except Exception as e:
                print(f"Error rating {vid_id}: {e}")
            if progress_callback:
                progress_callback(success_count, total)
            if delay > 0 and i < total - 1:
                time.sleep(delay)
        return success_count
