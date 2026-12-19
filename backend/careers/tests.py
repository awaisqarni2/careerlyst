"""Django integration tests; run after installing requirements."""
from django.test import TestCase,Client,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Profile,Job,SearchRun
from unittest.mock import patch
@override_settings(SECURE_SSL_REDIRECT=False)
class WorkspaceTests(TestCase):
    def setUp(self):
        self.c=Client();self.user=get_user_model().objects.create_user(username="one@example.com",email="one@example.com",password="LongTestPassword42!")
        self.c.force_login(self.user)
        Profile.objects.create(user=self.user,data={"name":"One","role":"Developer","skills":"React"})
    def test_profile_and_resume(self):
        self.assertEqual(self.c.get("/api/profile/").status_code,200)
        response=self.c.post("/api/resumes/",{"template":"editorial","ai":False},content_type="application/json")
        self.assertEqual(response.status_code,201); r=response.json()
        self.assertEqual(r["name"],"One")
        self.assertEqual(self.c.get(f"/api/resumes/{r['id']}/pdf/").status_code,400)
        self.c.put(f"/api/resumes/{r['id']}/", {**r,"approved":True},content_type="application/json")
        self.assertEqual(self.c.get(f"/api/resumes/{r['id']}/pdf/").status_code,200)
        dup=self.c.post(f"/api/resumes/{r['id']}/duplicate/")
        self.assertEqual(dup.status_code,201); d=dup.json()
        self.assertNotEqual(d["id"],r["id"]); self.assertFalse(d["approved"]); self.assertIn("(Copy)",d["title"])
        other=get_user_model().objects.create_user(username="other",password="AnotherPassword42!")
        self.c.force_login(other);self.assertEqual(self.c.get(f"/api/resumes/{r['id']}/").status_code,404)
    def test_refresh_after_profile_edit(self):
        SearchRun.objects.create(user=self.user,statuses=[])
        p=Profile.objects.get(user=self.user);p.data["role"]="Frontend Developer";p.save()
        with patch("careers.views.refresh",return_value=[]) as refresh:
            self.assertEqual(self.c.post("/api/jobs/refresh/").status_code,200)
            refresh.assert_called_once()
    def test_jobs_exclude_discovery(self):
        Job.objects.create(fingerprint="a",title="React Developer",company="Acme",description="React",location="Remote",mode="Remote",url="https://example.com/jobs/1",source="test",last_seen=timezone.now())
        Job.objects.create(fingerprint="b",title="React Developer",company="Unconfirmed",description="React",url="https://example.com/jobs/2",source="Tavily",last_seen=timezone.now(),discovery=True)
        self.assertEqual(self.c.get("/api/jobs/").json()["total"],1)

    def test_public_jobs_and_expiry(self):
        from datetime import timedelta
        for pk,expires,active in (("active",timezone.now()+timedelta(days=10),True),("expired",timezone.now()-timedelta(days=1),True),("closed",None,False)):
            Job.objects.create(fingerprint=pk,title="React Developer",company="Acme",description="React",url="https://example.com/"+pk,source="LinkedIn",sources=["LinkedIn"],last_seen=timezone.now(),expires_at=expires,is_active=active)
        self.c.logout()
        result=self.c.get("/api/jobs/?source=LinkedIn").json()
        self.assertEqual(result["total"],1);self.assertIsNone(result["items"][0]["score"])
        self.assertEqual(self.c.get(f"/api/jobs/{result['items'][0]['id']}/").status_code,200)
        self.assertEqual(self.c.get("/api/jobs/%s/"%Job.objects.get(fingerprint="expired").pk).status_code,404)
    def test_cv_upload_not_saved_without_review(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        f=SimpleUploadedFile("resume.txt",b"Test Candidate\nFrontend Developer\nSkills\nReact, JavaScript")
        r=self.c.post("/api/profile/import/",{"cv":f})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()["fields"]["role"],"Frontend Developer")
        self.assertEqual(Profile.objects.get(user=self.user).data["name"],"One")
    def test_15_day_posting_rule_expiry_and_closed(self):
        from datetime import timedelta
        now=timezone.now()
        # Kept: no expiry, posted 10 days ago (even if last_seen 10 days ago)
        Job.objects.create(fingerprint="recent10",title="React Developer",company="Acme",description="React",url="https://example.com/10",source="Jobicy",sources=["Jobicy"],posted=now-timedelta(days=10),last_seen=now-timedelta(days=10),is_active=True)
        # Hidden: no expiry, posted 16 days ago (even if last_seen today)
        Job.objects.create(fingerprint="old16",title="React Developer",company="Acme",description="React",url="https://example.com/16",source="Jobicy",sources=["Jobicy"],posted=now-timedelta(days=16),last_seen=now,is_active=True)
        # Kept: posted 25 days ago, but has future expiry date
        Job.objects.create(fingerprint="future_exp",title="React Developer",company="Acme",description="React",url="https://example.com/exp",source="Jobicy",sources=["Jobicy"],posted=now-timedelta(days=25),last_seen=now-timedelta(days=20),expires_at=now+timedelta(days=5),is_active=True)
        # Hidden: future expiry date, but closed (is_active=False)
        Job.objects.create(fingerprint="closed_future",title="React Developer",company="Acme",description="React",url="https://example.com/closed",source="Jobicy",sources=["Jobicy"],posted=now-timedelta(days=1),last_seen=now,expires_at=now+timedelta(days=10),is_active=False)
        # Hidden: no posted date, last_seen 16 days ago
        Job.objects.create(fingerprint="no_post_old",title="React Developer",company="Acme",description="React",url="https://example.com/nopost",source="Jobicy",sources=["Jobicy"],posted=None,last_seen=now-timedelta(days=16),is_active=True)
        res=self.c.get("/api/jobs/?all=1").json()
        urls={item["url"] for item in res["items"]}
        self.assertEqual(urls,{"https://example.com/10","https://example.com/exp"})
        self.assertTrue(res["has_stored_jobs"])
    def test_auto_refresh_skipped_when_stored_jobs_exist(self):
        Job.objects.create(fingerprint="stored1",title="React Developer",company="Acme",description="React",url="https://example.com/stored1",source="Jobicy",sources=["Jobicy"],posted=timezone.now(),last_seen=timezone.now(),is_active=True)
        with patch("careers.views.refresh",return_value=[]) as refresh:
            r=self.c.post("/api/jobs/refresh/?auto=1")
            self.assertEqual(r.status_code,200)
            refresh.assert_not_called()
        Job.objects.all().delete()
        with patch("careers.views.refresh",return_value=[]) as refresh:
            r=self.c.post("/api/jobs/refresh/?auto=1")
            self.assertEqual(r.status_code,200)
            refresh.assert_called_once()
    def test_public_sources_configured_by_default(self):
        res=self.c.get("/api/sources/").json()
        by_provider={s["provider"]:s for s in res["sources"]}
        for p in ("himalayas","jobicy","remoteok","arbeitnow"):
            self.assertIn(p,by_provider)
            self.assertTrue(by_provider[p]["configured"])
        self.assertEqual(by_provider["remoteok"]["name"],"Remote OK")

    def test_country_filter_and_for_me_current_location(self):
        now=timezone.now()
        Job.objects.create(fingerprint="in1",title="React Developer",company="Acme India",description="React",location="Bengaluru, India",mode="On-site",url="https://example.com/in1",source="LinkedIn",sources=["LinkedIn"],posted=now,last_seen=now,is_active=True)
        Job.objects.create(fingerprint="de1",title="React Developer",company="Berlin Co",description="React",location="Berlin, Deutschland",mode="On-site",url="https://example.com/de1",source="LinkedIn",sources=["LinkedIn"],posted=now,last_seen=now,is_active=True)
        Job.objects.create(fingerprint="pk1",title="React Developer",company="Lahore Labs",description="React",location="Lahore, Pakistan",mode="On-site",url="https://example.com/pk1",source="LinkedIn",sources=["LinkedIn"],posted=now,last_seen=now,is_active=True)
        Job.objects.create(fingerprint="rem1",title="React Developer",company="Global Co",description="React",location="Worldwide",mode="Remote",url="https://example.com/rem1",source="Jobicy",sources=["Jobicy"],posted=now,last_seen=now,is_active=True)
        # Empty country in browse mode -> all countries
        all_res=self.c.get("/api/jobs/?all=1").json()
        self.assertEqual(all_res["total"],4)
        # Specific country in browse mode (including Germany/Deutschland alias)
        de_res=self.c.get("/api/jobs/?all=1&country=Germany").json()
        self.assertEqual([j["url"] for j in de_res["items"]],["https://example.com/de1"])
        # Jobs For Me with detected current location (Pakistan) & no explicit country -> near + current country + remote
        for_me=self.c.get("/api/jobs/?all=0&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual({j["url"] for j in for_me["items"]},{"https://example.com/pk1","https://example.com/rem1"})
        # Jobs For Me with explicit country override (India) -> only India
        for_me_india=self.c.get("/api/jobs/?all=0&country=India&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual([j["url"] for j in for_me_india["items"]],["https://example.com/in1"])
        # Jobs For Me falls back to profile.location when no query location params are provided
        prof=Profile.objects.get(user=self.user)
        prof.data["location"]="Berlin, Germany"
        prof.save()
        for_me_profile_loc=self.c.get("/api/jobs/?all=0").json()
        self.assertEqual({j["url"] for j in for_me_profile_loc["items"]},{"https://example.com/de1","https://example.com/rem1"})

    def test_market_stats_cached_and_manual_refresh(self):
        from django.core.cache import cache
        cache.clear()
        now=timezone.now()
        Job.objects.create(fingerprint="st1",title="React Developer",company="Acme",description="React",location="Remote",mode="Remote",url="https://example.com/st1",source="Jobicy",sources=["Jobicy"],posted=now,last_seen=now,is_active=True)
        first=self.c.get("/api/stats/").json()
        self.assertEqual(first["total_active_jobs"],1)
        # Add another job; auto GET /api/stats/ should still return cached result
        Job.objects.create(fingerprint="st2",title="Python Engineer",company="Beta",description="Python",location="Remote",mode="Remote",url="https://example.com/st2",source="Jobicy",sources=["Jobicy"],posted=now,last_seen=now,is_active=True)
        cached=self.c.get("/api/stats/").json()
        self.assertEqual(cached["total_active_jobs"],1)
        self.assertEqual(cached["updated_at"],first["updated_at"])
        # Explicit refresh=1 should recompute and update cache
        refreshed=self.c.get("/api/stats/?refresh=1").json()
        self.assertEqual(refreshed["total_active_jobs"],2)
        after=self.c.get("/api/stats/").json()
        self.assertEqual(after["total_active_jobs"],2)

    def test_pakistan_default_and_new_public_sources(self):
        now=timezone.now()
        res=self.c.get("/api/sources/").json()
        by_provider={s["provider"]:s for s in res["sources"]}
        for p in ("linkedin","mustakbil","brightspyre","jobzpk","remotive","weworkremotely","workingnomads"):
            self.assertIn(p,by_provider)
            self.assertTrue(by_provider[p]["configured"])
        Job.objects.create(fingerprint="pk_def1",title="React Developer",company="Karachi Soft",description="React",location="Karachi, Pakistan",mode="On-site",url="https://example.com/pk_def1",source="Mustakbil (Pakistan)",sources=["Mustakbil (Pakistan)"],posted=now,last_seen=now,is_active=True)
        Job.objects.create(fingerprint="rem_def1",title="React Developer Intern",company="Global Co",description="React",location="Worldwide",mode="Remote",employment="Internship",url="https://example.com/rem_def1",source="Remotive",sources=["Remotive"],posted=now,last_seen=now,is_active=True)
        Job.objects.create(fingerprint="us_def1",title="React Developer",company="US Co",description="React",location="Austin, United States",mode="On-site",url="https://example.com/us_def1",source="LinkedIn",sources=["LinkedIn"],posted=now,last_seen=now,is_active=True)
        # Default for-me search without any location set should default to Pakistan + Remote
        for_me_default=self.c.get("/api/jobs/?all=0").json()
        self.assertEqual({j["url"] for j in for_me_default["items"]},{"https://example.com/pk_def1","https://example.com/rem_def1"})
        # Internship filter works cleanly
        intern_res=self.c.get("/api/jobs/?all=0&employment=Internship").json()
        self.assertEqual([j["url"] for j in intern_res["items"]],["https://example.com/rem_def1"])
