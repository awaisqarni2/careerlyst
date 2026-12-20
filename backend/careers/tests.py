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
        for p in ("linkedin","linkedin_posts","mustakbil","brightspyre","jobzpk","remotive","weworkremotely","workingnomads"):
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

    def test_sort_latest_best_match_and_nearby(self):
        from datetime import timedelta
        now=timezone.now()
        prof=Profile.objects.get(user=self.user)
        prof.data["skills"]="React, TypeScript, Node.js"
        prof.save()
        # 1) Newest, weak match, far away
        Job.objects.create(fingerprint="s_new",title="Accountant",company="US Firm",description="Tax and finance",location="New York, United States",mode="On-site",url="https://example.com/s_new",source="LinkedIn",sources=["LinkedIn"],posted=now,last_seen=now,is_active=True)
        # 2) Older, strong match (all 3 skills), remote
        Job.objects.create(fingerprint="s_match",title="React Developer",company="Global Co",description="React TypeScript Node.js Frontend",location="Worldwide",mode="Remote",url="https://example.com/s_match",source="Remotive",sources=["Remotive"],posted=now-timedelta(days=5),last_seen=now-timedelta(days=5),is_active=True)
        # 3) Middle age, moderate match (1 of 3 skills, still >= 35), same city (Lahore)
        Job.objects.create(fingerprint="s_near",title="Software Developer",company="Lahore Studio",description="React HTML CSS",location="Lahore, Pakistan",mode="On-site",url="https://example.com/s_near",source="Mustakbil (Pakistan)",sources=["Mustakbil (Pakistan)"],posted=now-timedelta(days=2),last_seen=now-timedelta(days=2),is_active=True)
        # 4) Same country (Karachi), older
        Job.objects.create(fingerprint="s_pk",title="Web Developer",company="Karachi Soft",description="HTML CSS",location="Karachi, Pakistan",mode="On-site",url="https://example.com/s_pk",source="Mustakbil (Pakistan)",sources=["Mustakbil (Pakistan)"],posted=now-timedelta(days=4),last_seen=now-timedelta(days=4),is_active=True)

        # Browse mode: sort=latest
        latest=self.c.get("/api/jobs/?all=1&sort=latest").json()
        self.assertEqual([j["url"] for j in latest["items"]],["https://example.com/s_new","https://example.com/s_near","https://example.com/s_pk","https://example.com/s_match"])

        # Browse mode: sort=best_match
        best=self.c.get("/api/jobs/?all=1&sort=best_match").json()
        self.assertEqual(best["items"][0]["url"],"https://example.com/s_match")
        self.assertEqual(best["items"][-1]["url"],"https://example.com/s_new")

        # Browse mode: sort=nearby (city > country > remote > other)
        nearby=self.c.get("/api/jobs/?all=1&sort=nearby&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual([j["url"] for j in nearby["items"]],["https://example.com/s_near","https://example.com/s_pk","https://example.com/s_match","https://example.com/s_new"])

        # Jobs For Me mode: sort=latest puts newer Lahore job ahead of older higher-score remote job
        fm_latest=self.c.get("/api/jobs/?all=0&sort=latest&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual(fm_latest["items"][0]["url"],"https://example.com/s_near")

        # Jobs For Me mode: sort=nearby puts same-city Lahore job first
        fm_nearby=self.c.get("/api/jobs/?all=0&sort=nearby&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual(fm_nearby["items"][0]["url"],"https://example.com/s_near")

        # Jobs For Me mode: sort=best_match puts highest score React Developer first
        fm_best=self.c.get("/api/jobs/?all=0&sort=best_match&user_city=Lahore&user_country=Pakistan").json()
        self.assertEqual(fm_best["items"][0]["url"],"https://example.com/s_match")

    def test_tailored_resume_keeps_only_relevant_skills_and_all_5_pdf_formats(self):
        from .services.resumes import TEMPLATES, draft, base_resume, pdf
        prof=Profile.objects.get(user=self.user)
        prof.data.update({
            "name":"Amina Khan",
            "role":"Full Stack Engineer",
            "skills":"Python, Django, PostgreSQL, Docker, AWS, REST API, React, TypeScript, Photoshop, Accounting, QuickBooks, Tax, SAP, WordPress",
            "experience":"Software Engineer | Acme | 2022 - Present\n• Built Photoshop banners for internal events.\n• Engineered Django REST APIs and PostgreSQL pipelines deployed on AWS Docker.",
            "education":"BS Computer Science | NUST | 2018 - 2022",
            "consent":True,
        })
        prof.save()
        job=Job.objects.create(
            fingerprint="py_be_1",
            title="Senior Python Backend Engineer",
            company="Stripe",
            description="Looking for a Python engineer skilled in Django, PostgreSQL, Docker, AWS, and REST API design.",
            location="Remote",
            mode="Remote",
            url="https://example.com/py_be_1",
            source="Remotive",
            sources=["Remotive"],
            posted=timezone.now(),
            last_seen=timezone.now(),
            is_active=True,
        )
        # 1) Deterministic job-tailored resume trims unrelated skills
        res=self.c.post("/api/resumes/",{"job_id":job.pk,"template":"swiss","ai":False},content_type="application/json")
        self.assertEqual(res.status_code,201)
        data=res.json()
        skills_text=data["sections"]["skills"]
        for expected in ("Python","Django","PostgreSQL","Docker","AWS","REST API"):
            self.assertIn(expected,skills_text)
        for unrelated in ("Photoshop","Accounting","QuickBooks","Tax","SAP"):
            self.assertNotIn(unrelated,skills_text)
        self.assertTrue(len(data["tailoring"]["trimmed_skills"])>=5)
        # Job-relevant experience bullet bubbles above unrelated bullet
        exp_lines=[ln for ln in data["sections"]["experience"].splitlines() if ln.startswith("•")]
        self.assertIn("Django",exp_lines[0])

        # 2) Custom pasted job posting works via API
        custom_res=self.c.post(
            "/api/resumes/",
            {
                "template":"modern",
                "ai":False,
                "custom_job":{
                    "title":"Frontend React Engineer",
                    "company":"Vercel",
                    "description":"Build modern React and TypeScript web applications.",
                },
            },
            content_type="application/json",
        )
        self.assertEqual(custom_res.status_code,201)
        cdata=custom_res.json()
        self.assertIn("React",cdata["sections"]["skills"])
        self.assertIn("TypeScript",cdata["sections"]["skills"])
        self.assertNotIn("Accounting",cdata["sections"]["skills"])
        self.assertEqual(cdata["job_title"],"Frontend React Engineer")

        # 3) AI draft respects skill pruning and never re-adds unselected profile skills
        mock_ai_resp={
            "choices":[{
                "message":{
                    "content":'{"headline":"Python Backend Engineer","template":"classic","accent":"","sections":{"summary":"Backend engineer focused on Python, Django, and AWS.","skills":"Python · Django · PostgreSQL · Docker · AWS · REST API","experience":"Software Engineer | Acme | 2022 - Present\\n• Engineered Django REST APIs and PostgreSQL pipelines on AWS Docker."},"tailoring_notes":["Kept only 6 backend skills matching the job posting."]}'
                }
            }]
        }
        base=base_resume(prof.data,{"title":job.title,"company":job.company,"description":job.description},"classic")
        with patch("careers.services.resumes.http",return_value=mock_ai_resp):
            ai_out=draft(prof.data,{"title":job.title,"company":job.company,"description":job.description},base,"Tailor","",[],[{"provider":"openai","key":"sk-test","model":"gpt-4o-mini","label":"OpenAI","vision":False}])
        self.assertNotIn("Accounting",ai_out["sections"]["skills"])
        self.assertNotIn("Photoshop",ai_out["sections"]["skills"])
        self.assertIn("Python",ai_out["sections"]["skills"])
        self.assertTrue(len(ai_out["tailoring"]["notes"])>=1)

        # 4) All Top 5 professional resume formats export valid PDFs
        self.assertEqual(set(TEMPLATES.keys()),{"classic","executive","modern","editorial","swiss"})
        for tpl in ("classic","executive","modern","editorial","swiss"):
            pdf_bytes=pdf({**data,"template":tpl})
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"),f"Invalid PDF for template {tpl}")
            self.assertGreater(len(pdf_bytes),1000)

    def test_linkedin_posts_internship_web_search(self):
        from .services.scraper import _parse_linkedin_posts_rss, fetch_linkedin_posts
        from .services.providers import row
        from .services.matching import clean
        sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>📢 #Hiring WE ARE HIRING! Software Engineering Intern at Arbexel Technologies in Lahore. Apply through https://lnkd.in/abc123 - LinkedIn</title>
            <link>https://news.google.com/rss/articles/test-pk-1</link>
            <pubDate>Thu, 17 Dec 2026 07:22:46 GMT</pubDate>
            <source url="https://www.linkedin.com">LinkedIn</source>
          </item>
          <item>
            <title>🌍 SPRING VIRTUAL INTERNSHIP PROGRAM 2027 — Applications Are Now Open! Remote internship worldwide. - LinkedIn</title>
            <link>https://news.google.com/rss/articles/test-rem-1</link>
            <pubDate>Mon, 14 Dec 2026 10:45:01 GMT</pubDate>
            <source url="https://www.linkedin.com">LinkedIn</source>
          </item>
          <item>
            <title>I am happy to share that I have successfully completed my 6 week internship at State Bank of Pakistan! - LinkedIn</title>
            <link>https://news.google.com/rss/articles/test-completed</link>
            <pubDate>Wed, 16 Dec 2026 09:00:00 GMT</pubDate>
            <source url="https://www.linkedin.com">LinkedIn</source>
          </item>
          <item>
            <title>Applications Open | Ph.D. in Pharmacy Practice | 2027-2028 - LinkedIn</title>
            <link>https://news.google.com/rss/articles/test-phd</link>
            <pubDate>Wed, 16 Dec 2026 09:00:00 GMT</pubDate>
            <source url="https://www.linkedin.com">LinkedIn</source>
          </item>
        </channel></rss>"""
        parsed = _parse_linkedin_posts_rss(sample_rss, default_scope="pakistan")
        self.assertEqual(len(parsed), 2)
        pk_item, rem_item = parsed[0], parsed[1]
        self.assertEqual(pk_item["company"], "Arbexel Technologies")
        self.assertEqual(pk_item["location"], "Lahore, Pakistan")
        self.assertEqual(pk_item["employment"], "Internship")
        self.assertTrue(any(o["url"] == "https://lnkd.in/abc123" for o in pk_item["apply_options"]))
        self.assertEqual(rem_item["mode"], "Remote")
        self.assertEqual(rem_item["location"], "Worldwide")

        with patch("careers.services.scraper._fetch_xml", return_value=sample_rss):
            rows = fetch_linkedin_posts({"label": "LinkedIn Posts (Internships)"}, {"role": "Software Engineer"}, row, clean)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["employment"] == "Internship" and not r["discovery"] for r in rows))
        self.assertEqual(rows[0]["metadata"]["provider"], "linkedin_posts")
        self.assertEqual(rows[0]["metadata"]["providerCountry"], "pk")

    def test_unavailable_sources_hidden_and_admin_toggle(self):
        from .models import Integration, SiteSettings
        # Seed enabled integrations that are missing credentials/boards
        Integration.objects.create(provider="tavily",label="Tavily",enabled=True,priority=1)
        Integration.objects.create(provider="jooble",label="Jooble",enabled=True,priority=2)
        Integration.objects.create(provider="lever",label="Lever",enabled=True,priority=3)
        # Mark one public feed as unavailable in the latest SearchRun
        SearchRun.objects.create(user=self.user,statuses=[{"source":"Jobicy","status":"unavailable","reason":"Timeout"}])
        with patch.dict("os.environ",{"TAVILY_API_KEY":"","JOOBLE_API_KEY":"","ADZUNA_API_KEY":"","ADZUNA_APP_ID":"","JSEARCH_API_KEY":"","LEVER_BOARDS":""}):
            res=self.c.get("/api/sources/").json()
        providers={s["provider"] for s in res["sources"]}
        self.assertNotIn("tavily",providers)
        self.assertNotIn("jooble",providers)
        self.assertNotIn("lever",providers)
        self.assertNotIn("jobicy",providers)
        self.assertIn("remoteok",providers)
        self.assertFalse(res["hide_source_data"])

        # Create a job to verify source website data hiding
        job=Job.objects.create(
            fingerprint="hide-src-1",
            title="React Developer",
            company="Acme",
            description="React",
            location="Remote",
            mode="Remote",
            url="https://example.com/jobs/hide-1",
            source="Remote OK",
            sources=["Remote OK"],
            metadata={"applyOptions":[{"publisher":"Remote OK","url":"https://example.com/apply"}]},
            last_seen=timezone.now(),
            is_active=True,
        )

        # Non-admin cannot toggle hide_source_data
        forbidden=self.c.post("/api/settings/",{"hide_source_data":True},content_type="application/json")
        self.assertEqual(forbidden.status_code,403)

        # Admin can hide all source website data
        admin_user=get_user_model().objects.create_user(username="admin@example.com",email="admin@example.com",password="AdminPass12345!",is_staff=True)
        self.c.force_login(admin_user)
        toggle_on=self.c.post("/api/settings/",{"hide_source_data":True},content_type="application/json")
        self.assertEqual(toggle_on.status_code,200)
        self.assertTrue(toggle_on.json()["hide_source_data"])
        self.assertTrue(SiteSettings.load().hide_source_data)

        # Session, sources, jobs list, and job detail hide source website data
        self.assertTrue(self.c.get("/api/session/").json()["hide_source_data"])
        src_hidden=self.c.get("/api/sources/").json()
        self.assertTrue(src_hidden["hide_source_data"])
        self.assertEqual(src_hidden["sources"],[])
        self.assertEqual(src_hidden["last_run"],[])

        jobs_hidden=self.c.get("/api/jobs/?all=1").json()
        self.assertEqual(jobs_hidden["items"][0]["source"],"")
        self.assertEqual(jobs_hidden["items"][0]["sources"],[])
        self.assertNotIn("applyOptions",jobs_hidden["items"][0])

        detail_hidden=self.c.get(f"/api/jobs/{job.pk}/").json()
        self.assertEqual(detail_hidden["source"],"")
        self.assertEqual(detail_hidden["sources"],[])
        self.assertNotIn("applyOptions",detail_hidden)

        # Admin can turn source data back on
        toggle_off=self.c.post("/api/settings/",{"hide_source_data":False},content_type="application/json")
        self.assertEqual(toggle_off.status_code,200)
        self.assertFalse(toggle_off.json()["hide_source_data"])
        src_shown=self.c.get("/api/sources/").json()
        self.assertFalse(src_shown["hide_source_data"])
        self.assertGreater(len(src_shown["sources"]),0)

    def test_admin_without_trailing_slash_redirects_to_admin(self):
        res=self.c.get("/admin",follow=False)
        self.assertEqual(res.status_code,302)
        self.assertEqual(res["Location"],"/admin/")

    def test_seed_integrations_and_env_fallback_on_decrypt_error(self):
        from django.core.management import call_command
        from .models import Integration
        from .services.integrations import configs
        # Existing disabled groq record should be enabled by seed_integrations when GROQ_API_KEY is set
        Integration.objects.create(provider="groq",label="Groq",model_name="openai/gpt-oss-120b",enabled=False,priority=11)
        with patch.dict("os.environ",{"GROQ_API_KEY":"gsk_test_key_123"}):
            call_command("seed_integrations")
            obj=Integration.objects.get(provider="groq")
            self.assertTrue(obj.enabled)
            # Even if encrypted_key cannot be decrypted (e.g. SECRET_KEY rotated), env fallback must work
            obj.encrypted_key="corrupted-fernet-token"
            obj.save(update_fields=["encrypted_key"])
            cfgs={c["provider"]:c for c in configs()}
            self.assertEqual(cfgs["groq"]["key"],"gsk_test_key_123")
