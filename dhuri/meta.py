"""Official Meta Graph API client for Instagram and Facebook Pages.

Uses the local-file upload flow for reels, so no public video URL is needed. The final publish call
is never blindly retried: after an unclear answer the account is checked for the post first.
"""
import os
import time

from .core import HttpError, config, http


class TokenExpired(RuntimeError):
    pass


class Meta:
    def __init__(self, token=None, page_id=None, ig_id=None, graph=None, rupload=None, wait=5):
        env, v = os.environ, config("settings")["graph_version"]
        self.token = token or env.get("META_ACCESS_TOKEN")
        self.page_id, self.ig_id = page_id or env.get("FB_PAGE_ID"), ig_id or env.get("IG_USER_ID")
        self.v = v
        self.graph = graph or f"https://graph.facebook.com/{v}"
        self.rupload = rupload or "https://rupload.facebook.com"
        self.wait, self._page_token = wait, None

    def missing(self):
        """Only the token is needed from you: the Instagram account is found by its name."""
        wants_page = bool(config("settings")["expected_accounts"]["facebook"])
        if self.token and (not self.ig_id or (wants_page and not self.page_id)):
            try:
                self._find_accounts()
            except HttpError as e:
                if not self.ig_id:
                    raise
                print(" - could not look up the Facebook Page:", e)
        return [n for n, v in (("META_ACCESS_TOKEN", self.token), ("IG_USER_ID", self.ig_id)) if not v]

    @property
    def fb_enabled(self):
        return bool(self.page_id) and bool(config("settings")["expected_accounts"]["facebook"])

    def _find_accounts(self):
        """Look through the token's Pages for the Instagram account named in config/settings.yml."""
        want = [x.lower() for x in config("settings")["expected_accounts"]["instagram"]]
        for p in self.call("GET", "me/accounts", fields="name,instagram_business_account", limit=100).get("data", []):
            ig = (p.get("instagram_business_account") or {}).get("id")
            if ig and self.call("GET", ig, fields="username").get("username", "").lower() in want:
                self.ig_id, self.page_id = self.ig_id or ig, self.page_id or p["id"]
                return

    def call(self, method, path, retries=3, token=None, **params):
        # the token travels in a header, so it can never appear in a logged URL
        try:
            kw = {"params": params} if method == "GET" else {"data": params}
            return http(method, f"{self.graph}/{path}", retries=retries, backoff=self.wait / 4,
                        headers={"Authorization": f"Bearer {token or self.token}"}, **kw)
        except HttpError as e:
            if (e.body.get("error") or {}).get("code") in (190, 102):
                raise TokenExpired("Meta access token is invalid or expired; create a new one and update the META_ACCESS_TOKEN secret") from e
            raise

    def page_token(self):
        if not self._page_token:
            self._page_token = self.call("GET", self.page_id, fields="access_token")["access_token"]
        return self._page_token

    def check_accounts(self):
        """Confirm the token works and points at this brand's accounts, not some other page."""
        want = config("settings")["expected_accounts"]
        ig = self.call("GET", self.ig_id, fields="username")
        if ig["username"].lower() not in want["instagram"]:
            raise RuntimeError(f"IG_USER_ID is @{ig['username']}, which is not in expected_accounts; refusing to post")
        page = ""
        if self.fb_enabled:
            p = self.call("GET", self.page_id, fields="name,instagram_business_account")
            if p["name"].strip().lower() not in [x.lower() for x in want["facebook"]]:
                raise RuntimeError(f"FB_PAGE_ID is the page '{p['name']}', which is not in expected_accounts; refusing to post")
            page = p["name"]
        return page, ig["username"]

    def find_location(self, query="Dhuri"):
        """Facebook place id for the Instagram location tag. IG_LOCATION_ID wins; otherwise try a page search once."""
        if os.environ.get("IG_LOCATION_ID"):
            return os.environ["IG_LOCATION_ID"]
        try:
            for p in self.call("GET", "pages/search", q=query, fields="id,name,location", limit=10).get("data", []):
                loc = p.get("location") or {}
                if loc.get("city", "").lower() == query.lower() and loc.get("country") in ("India", "IN"):
                    return p["id"]
        except Exception:  # the search needs an extra Meta permission; a post without a location tag is fine
            pass
        return None

    def token_info(self):
        d = self.call("GET", "debug_token", input_token=self.token).get("data", {})
        exp = d.get("expires_at") or 0
        days = None if not exp else int((exp - time.time()) / 86400)
        need = {"instagram_basic", "instagram_content_publish", "pages_manage_posts", "pages_read_engagement", "pages_show_list"}
        return {"valid": bool(d.get("is_valid")), "days_left": days, "missing_scopes": sorted(need - set(d.get("scopes") or []))}

    def _upload(self, url, path, token):
        with open(path, "rb") as f:
            body = f.read()
        r = http("POST", url, retries=3, backoff=self.wait / 4, timeout=300, data=body,
                 headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(body)), "Content-Type": "application/octet-stream"})
        if not r.get("success", True):
            raise RuntimeError(f"upload was not accepted: {r}")

    def _poll(self, path, fields, done, failed, tries=60, token=None):
        for _ in range(tries):
            r = self.call("GET", path, fields=fields, token=token)
            if failed(r):
                raise RuntimeError(f"Meta could not process the video: {r}")
            if done(r):
                return r
            time.sleep(self.wait)
        raise RuntimeError("Meta did not finish processing in time; the next run will pick this up")

    # -------------------------------------------------------- Instagram
    def ig_find(self, marker):
        for m in self.call("GET", f"{self.ig_id}/media", fields="id,caption,permalink", limit=30).get("data", []):
            if marker in (m.get("caption") or ""):
                return m
        return None

    def ig_reel(self, path, caption, marker, state, save, cover_url=None, location_id=None):
        done = self.ig_find(marker)
        if done:
            return done
        quota = self.call("GET", f"{self.ig_id}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
        if quota.get("quota_usage", 0) >= (quota.get("config") or {}).get("quota_total", 100):
            raise RuntimeError("Instagram publishing limit reached for the last 24 hours")
        cid = state.get("container")
        if cid and self.call("GET", cid, fields="status_code").get("status_code") not in ("FINISHED", "IN_PROGRESS"):
            cid = None
        # Meta now and then rejects a good file, on upload or while processing it. A new container, after a
        # growing pause, usually takes it; the last try also drops the cover and place, the other usual cause.
        tries = 4
        for attempt in range(tries):
            try:
                if not cid:
                    extra = {}
                    if attempt < tries - 1:
                        extra = {k: v for k, v in (("cover_url", cover_url), ("location_id", location_id)) if v}
                    cid = self.call("POST", f"{self.ig_id}/media", media_type="REELS", upload_type="resumable", caption=caption,
                                    share_to_feed="true", is_ai_generated="true", **extra)["id"]
                    self._upload(f"{self.rupload}/ig-api-upload/{self.v}/{cid}", path, self.token)
                    state["container"] = cid
                    save()
                self._poll(cid, "status_code,status", lambda r: r.get("status_code") == "FINISHED", lambda r: r.get("status_code") in ("ERROR", "EXPIRED"))
                break
            except TokenExpired:
                raise
            except RuntimeError as e:
                if attempt == tries - 1 or not any(x in str(e) for x in ("ProcessingFailedError", "could not process")):
                    raise
                print(f" - instagram rejected try {attempt + 1}, trying again")
                state.pop("container", None)
                cid = None
                time.sleep(self.wait * 6 * 2 ** attempt)
        try:
            mid = self.call("POST", f"{self.ig_id}/media_publish", retries=0, creation_id=cid)["id"]
        except HttpError:
            time.sleep(self.wait)
            done = self.ig_find(marker)
            if not done:
                raise
            return done
        return self.call("GET", mid, fields="id,permalink")

    def ig_story(self, path):
        cid = self.call("POST", f"{self.ig_id}/media", media_type="STORIES", upload_type="resumable")["id"]
        self._upload(f"{self.rupload}/ig-api-upload/{self.v}/{cid}", path, self.token)
        self._poll(cid, "status_code,status", lambda r: r.get("status_code") == "FINISHED", lambda r: r.get("status_code") in ("ERROR", "EXPIRED"))
        return self.call("POST", f"{self.ig_id}/media_publish", retries=0, creation_id=cid)["id"]

    def ig_images(self, urls, caption=None):
        """A carousel of public JPEG URLs."""
        kids = [self.call("POST", f"{self.ig_id}/media", image_url=u, is_carousel_item="true")["id"] for u in urls[:10]]
        cid = self.call("POST", f"{self.ig_id}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
        self._poll(cid, "status_code", lambda r: r.get("status_code") == "FINISHED", lambda r: r.get("status_code") in ("ERROR", "EXPIRED"))
        return self.call("POST", f"{self.ig_id}/media_publish", retries=0, creation_id=cid)

    # -------------------------------------------------------- Facebook
    def fb_find(self, marker):
        for m in self.call("GET", f"{self.page_id}/video_reels", token=self.page_token(), fields="id,description,permalink_url", limit=30).get("data", []):
            if marker in (m.get("description") or ""):
                return m
        return None

    def fb_reel(self, path, caption, marker, state, save, cover_url=None):
        done = self.fb_find(marker)
        if done:
            return {"id": done["id"], "permalink": done.get("permalink_url")}
        tok = self.page_token()
        vid = self.call("POST", f"{self.page_id}/video_reels", token=tok, upload_phase="start")["video_id"]
        self._upload(f"{self.rupload}/video-upload/{self.v}/{vid}", path, tok)
        state["container"] = vid
        save()
        try:
            self.call("POST", f"{self.page_id}/video_reels", retries=0, token=tok, upload_phase="finish", video_id=vid, video_state="PUBLISHED", description=caption)
        except HttpError:
            time.sleep(self.wait)
            if not self.fb_find(marker):
                raise
        phase = lambda r, k: ((r.get("status") or {}).get(k) or {}).get("status")
        self._poll(vid, "status", lambda r: phase(r, "publishing_phase") == "complete" or (r.get("status") or {}).get("video_status") == "ready",
                   lambda r: (r.get("status") or {}).get("video_status") == "error", token=tok)
        link = self.call("GET", vid, token=tok, fields="permalink_url").get("permalink_url", "")
        return {"id": vid, "permalink": f"https://www.facebook.com{link}" if link.startswith("/") else link}

    def fb_story(self, path):
        tok = self.page_token()
        vid = self.call("POST", f"{self.page_id}/video_stories", token=tok, upload_phase="start")["video_id"]
        self._upload(f"{self.rupload}/video-upload/{self.v}/{vid}", path, tok)
        r = self.call("POST", f"{self.page_id}/video_stories", retries=0, token=tok, upload_phase="finish", video_id=vid)
        return r.get("post_id") or vid

    # -------------------------------------------------------- numbers and comments
    def ig_metrics(self, mid):
        out = {}
        for group in ("reach,views,likes,comments,shares,saved,total_interactions", "ig_reels_avg_watch_time"):
            try:
                for m in self.call("GET", f"{mid}/insights", metric=group).get("data", []):
                    out[m["name"]] = m["values"][0]["value"]
            except HttpError:
                pass  # not offered for this post; leave it out, never guess
        return out

    def fb_metrics(self, vid):
        try:
            return {m["name"]: m["values"][0]["value"] for m in self.call("GET", f"{vid}/video_insights", token=self.page_token()).get("data", [])}
        except HttpError:
            return {}

    def followers(self):
        return self.call("GET", self.ig_id, fields="followers_count").get("followers_count")

    def comments(self, mid):
        return self.call("GET", f"{mid}/comments", fields="id,text,timestamp", limit=50).get("data", [])
